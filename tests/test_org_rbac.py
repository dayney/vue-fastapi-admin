import csv
import io
import unittest
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import lifespan
from app.api.v1.apis import apis_router
from app.api.v1.base import base_router
from app.api.v1.depts import depts_router
from app.api.v1.menus import menus_router
from app.api.v1.menus.api_binding import router as menu_api_binding_router
from app.api.v1.posts import posts_router
from app.api.v1.roles import roles_router
from app.api.v1.roles.members import router as role_members_router
from app.api.v1.users import users_router
from app.api.v1.users.import_export import admin_router as user_admin_ie_router
from app.api.v1.users.import_export import preferences_router as user_preferences_router
from app.core import database
from app.core.data_scope import (
    build_data_scope_filter,
    get_accessible_dept_ids,
    get_user_effective_apis,
    invalidate_permission_cache,
)
from app.core.dependency import DependPermission
from app.core.init_app import make_middlewares, register_exceptions
from app.core.masking import mask_email, mask_phone
from app.models.admin import Api, Dept, Menu, Role, User
from app.models.enums import CommonStatus, DataScope
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


def _build_org_rbac_test_app() -> FastAPI:
    """构建挂载 Wave 2 组织权限增量路由的独立测试应用，不修改生产全局 app。"""
    test_app = FastAPI(middleware=make_middlewares(), lifespan=lifespan)
    register_exceptions(test_app)

    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(base_router, prefix="/base")
    v1.include_router(users_router, prefix="/user", dependencies=[DependPermission])
    v1.include_router(user_admin_ie_router, prefix="/user", dependencies=[DependPermission])
    v1.include_router(user_preferences_router, prefix="/user")
    v1.include_router(roles_router, prefix="/role", dependencies=[DependPermission])
    v1.include_router(role_members_router, prefix="/role", dependencies=[DependPermission])
    v1.include_router(menus_router, prefix="/menu", dependencies=[DependPermission])
    v1.include_router(menu_api_binding_router, prefix="/menu", dependencies=[DependPermission])
    v1.include_router(apis_router, prefix="/api", dependencies=[DependPermission])
    v1.include_router(depts_router, prefix="/dept", dependencies=[DependPermission])
    v1.include_router(posts_router, prefix="/post", dependencies=[DependPermission])

    test_app.include_router(v1)
    return test_app


class TestOrgRbacEnhancements(unittest.TestCase):
    """覆盖岗位管理、数据权限引擎、角色成员增强、按钮绑定 API、用户批量保护与导入导出。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        cls.test_app = _build_org_rbac_test_app()
        cls._client_cm = TestClient(cls.test_app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login(cls.client, "admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}

    @classmethod
    def tearDownClass(cls):
        cls._client_cm.__exit__(None, None, None)

    @staticmethod
    def _login(client: TestClient, username: str, password: str) -> str:
        resp = client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    def _create_dept(self, name: str, parent_id: int = 0) -> int:
        resp = self.client.post(
            "/api/v1/dept/create",
            json={"name": name, "parent_id": parent_id, "sort": 1, "desc": name},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _fetch_id() -> int:
            async with database.AsyncSessionLocal() as session:
                dept_id = await session.scalar(select(Dept.id).where(Dept.name == name, Dept.deleted_at.is_(None)))
                assert dept_id is not None
                return int(dept_id)

        return self.client.portal.call(_fetch_id)

    def _create_role(self, name: str, code: str, data_scope: int = DataScope.ALL.value) -> int:
        resp = self.client.post(
            "/api/v1/role/create",
            json={"name": name, "code": code, "data_scope": data_scope},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _fetch_id() -> int:
            async with database.AsyncSessionLocal() as session:
                role_id = await session.scalar(select(Role.id).where(Role.name == name, Role.deleted_at.is_(None)))
                assert role_id is not None
                return int(role_id)

        return self.client.portal.call(_fetch_id)

    def _create_user(
        self,
        *,
        username: str,
        email: str,
        phone: str | None = None,
        password: str = "UserPass!2026",
        dept_id: int | None = None,
        role_ids: list[int] | None = None,
        post_ids: list[int] | None = None,
        is_superuser: bool = False,
    ) -> int:
        resp = self.client.post(
            "/api/v1/user/create",
            json={
                "username": username,
                "email": email,
                "phone": phone,
                "password": password,
                "status": CommonStatus.NORMAL.value,
                "is_superuser": is_superuser,
                "dept_id": dept_id,
                "role_ids": role_ids or [],
                "post_ids": post_ids or [],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _fetch_id() -> int:
            async with database.AsyncSessionLocal() as session:
                user_id = await session.scalar(
                    select(User.id).where(User.username == username, User.deleted_at.is_(None))
                )
                assert user_id is not None
                return int(user_id)

        return self.client.portal.call(_fetch_id)

    def test_01_post_crud_delete_guard_and_export(self):
        # 创建两个岗位（启用 + 停用）
        r1 = self.client.post(
            "/api/v1/post/create",
            json={
                "code": "be_dev",
                "name": "后端工程师",
                "sort": 1,
                "status": CommonStatus.NORMAL.value,
                "remark": "后端",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        r2 = self.client.post(
            "/api/v1/post/create",
            json={"code": "qa_old", "name": "测试专员", "sort": 2, "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)

        # 编码与名称唯一校验
        dup_code = self.client.post(
            "/api/v1/post/create",
            json={"code": "be_dev", "name": "另一个名称"},
            headers=self.admin_headers,
        )
        self.assertEqual(dup_code.status_code, 400)
        dup_name = self.client.post(
            "/api/v1/post/create",
            json={"code": "other_code", "name": "后端工程师"},
            headers=self.admin_headers,
        )
        self.assertEqual(dup_name.status_code, 400)

        # 分页列表与条件筛选
        list_resp = self.client.get(
            "/api/v1/post/list",
            params={"page": 1, "page_size": 10, "code": "be_"},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        self.assertEqual(list_resp.json()["total"], 1)
        post_id = list_resp.json()["data"][0]["id"]

        # GET /all 仅返回启用岗位
        all_resp = self.client.get("/api/v1/post/all", headers=self.admin_headers)
        self.assertEqual(all_resp.status_code, 200, all_resp.text)
        all_codes = {item["code"] for item in all_resp.json()["data"]}
        self.assertIn("be_dev", all_codes)
        self.assertNotIn("qa_old", all_codes)

        # GET /get 与 POST /update
        get_resp = self.client.get("/api/v1/post/get", params={"id": post_id}, headers=self.admin_headers)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["data"]["code"], "be_dev")

        upd_resp = self.client.post(
            "/api/v1/post/update",
            json={"id": post_id, "name": "高级后端工程师", "sort": 10},
            headers=self.admin_headers,
        )
        self.assertEqual(upd_resp.status_code, 200, upd_resp.text)

        # 导出 CSV（UTF-8 BOM）
        exp_resp = self.client.get(
            "/api/v1/post/export",
            params={"code": "be_dev"},
            headers=self.admin_headers,
        )
        self.assertEqual(exp_resp.status_code, 200)
        self.assertTrue(exp_resp.content.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(exp_resp.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][1:3], ["岗位编码", "岗位名称"])
        self.assertEqual(rows[1][1:3], ["be_dev", "高级后端工程师"])

        # 用户关联该岗位时禁止删除
        bound_uid = self._create_user(
            username="post_bound_u",
            email="post_bound_u@example.com",
            post_ids=[post_id],
        )
        del_blocked = self.client.delete("/api/v1/post/delete", params={"id": post_id}, headers=self.admin_headers)
        self.assertEqual(del_blocked.status_code, 400)
        self.assertIn("已关联用户", del_blocked.json()["msg"])

        # 解绑岗位后可以正常软删除，且软删除后同编码可重建
        unbind_resp = self.client.post(
            "/api/v1/user/update",
            json={"id": bound_uid, "post_ids": []},
            headers=self.admin_headers,
        )
        self.assertEqual(unbind_resp.status_code, 200, unbind_resp.text)
        del_ok = self.client.delete("/api/v1/post/delete", params={"id": post_id}, headers=self.admin_headers)
        self.assertEqual(del_ok.status_code, 200, del_ok.text)

        recreate_ok = self.client.post(
            "/api/v1/post/create",
            json={"code": "be_dev", "name": "高级后端工程师"},
            headers=self.admin_headers,
        )
        self.assertEqual(recreate_ok.status_code, 200, recreate_ok.text)

    def test_02_data_scope_five_modes_and_multi_role_union(self):
        root_dept = self._create_dept("总公司")
        dept_a = self._create_dept("研发部", parent_id=root_dept)
        dept_a1 = self._create_dept("后端组", parent_id=dept_a)
        dept_b = self._create_dept("产品部", parent_id=root_dept)
        dept_ext = self._create_dept("外包事业部")

        role_all = self._create_role("DS_ALL", "ds_all", DataScope.ALL.value)
        role_dept_child = self._create_role("DS_DEPT_CHILD", "ds_dept_child", DataScope.DEPT_AND_CHILD.value)
        role_dept = self._create_role("DS_DEPT", "ds_dept", DataScope.DEPT.value)
        role_custom = self._create_role("DS_CUSTOM", "ds_custom", DataScope.CUSTOM.value)
        role_self = self._create_role("DS_SELF", "ds_self", DataScope.SELF.value)

        # 通过新接口设置 CUSTOM 角色部门列表
        set_custom = self.client.post(
            "/api/v1/role/data_scope",
            json={
                "role_id": role_custom,
                "data_scope": DataScope.CUSTOM.value,
                "data_scope_dept_ids": [dept_b, dept_ext],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(set_custom.status_code, 200, set_custom.text)

        # 非法部门 ID 拦截
        bad_custom = self.client.post(
            "/api/v1/role/data_scope",
            json={"role_id": role_custom, "data_scope": DataScope.CUSTOM.value, "data_scope_dept_ids": [999999]},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_custom.status_code, 400)

        u_root = self._create_user(username="u_root", email="u_root@example.com", dept_id=root_dept)
        u_a = self._create_user(username="u_dept_a", email="u_dept_a@example.com", dept_id=dept_a)
        u_a1 = self._create_user(username="u_dept_a1", email="u_dept_a1@example.com", dept_id=dept_a1)
        u_b = self._create_user(username="u_dept_b", email="u_dept_b@example.com", dept_id=dept_b)
        u_ext = self._create_user(username="u_ext", email="u_ext@example.com", dept_id=dept_ext)

        test_user_ids = [u_root, u_a, u_a1, u_b, u_ext]

        async def _verify_scopes() -> dict[str, Any]:
            async with database.AsyncSessionLocal() as session:
                admin_user = await session.scalar(select(User).where(User.username == "admin"))
                assert admin_user is not None
                su_depts = await get_accessible_dept_ids(session, admin_user)
                su_filter = await build_data_scope_filter(session, admin_user, dept_col=User.dept_id, user_col=User.id)

                async def query_visible_ids(
                    role_ids: list[int], target_user_id: int
                ) -> tuple[set[int] | None, set[int]]:
                    target = await session.scalar(select(User).where(User.id == target_user_id))
                    assert target is not None
                    roles = (
                        list((await session.scalars(select(Role).where(Role.id.in_(role_ids)))).all())
                        if role_ids
                        else []
                    )
                    # 临时替换关联角色并在 session 中校验数据权限引擎计算（不提交）
                    loaded = await session.scalar(
                        select(User).options(selectinload(User.roles)).where(User.id == target_user_id)
                    )
                    assert loaded is not None
                    loaded.roles = roles
                    await session.flush()

                    accessible = await get_accessible_dept_ids(session, loaded)
                    clauses = await build_data_scope_filter(session, loaded, dept_col=User.dept_id, user_col=User.id)
                    rows = (await session.scalars(select(User.id).where(User.id.in_(test_user_ids), *clauses))).all()
                    return accessible, set(rows)

                all_depts, all_visible = await query_visible_ids([role_all], u_a)
                dc_depts, dc_visible = await query_visible_ids([role_dept_child], u_a)
                d_depts, d_visible = await query_visible_ids([role_dept], u_a)
                c_depts, c_visible = await query_visible_ids([role_custom], u_a)
                s_depts, s_visible = await query_visible_ids([role_self], u_a)
                union_depts, union_visible = await query_visible_ids([role_dept, role_custom], u_a)
                union_self_depts, union_self_visible = await query_visible_ids([role_custom, role_self], u_a)
                no_role_depts, no_role_visible = await query_visible_ids([], u_a)
                await session.rollback()

                return {
                    "su_depts": su_depts,
                    "su_filter": su_filter,
                    "all": (all_depts, all_visible),
                    "dept_child": (dc_depts, dc_visible),
                    "dept": (d_depts, d_visible),
                    "custom": (c_depts, c_visible),
                    "self": (s_depts, s_visible),
                    "union_dc": (union_depts, union_visible),
                    "union_cs": (union_self_depts, union_self_visible),
                    "no_role": (no_role_depts, no_role_visible),
                }

        res = self.client.portal.call(_verify_scopes)
        self.assertIsNone(res["su_depts"])
        self.assertEqual(res["su_filter"], [])
        self.assertIsNone(res["all"][0])
        self.assertEqual(res["all"][1], {u_root, u_a, u_a1, u_b, u_ext})
        self.assertEqual(res["dept_child"][0], {dept_a, dept_a1})
        self.assertEqual(res["dept_child"][1], {u_a, u_a1})
        self.assertEqual(res["dept"][0], {dept_a})
        self.assertEqual(res["dept"][1], {u_a})
        self.assertEqual(res["custom"][0], {dept_b, dept_ext})
        self.assertEqual(res["custom"][1], {u_b, u_ext})
        self.assertEqual(res["self"][0], set())
        self.assertEqual(res["self"][1], {u_a})
        # 多角色并集：DEPT(dept_a) ∪ CUSTOM(dept_b, dept_ext)
        self.assertEqual(res["union_dc"][0], {dept_a, dept_b, dept_ext})
        self.assertEqual(res["union_dc"][1], {u_a, u_b, u_ext})
        # 多角色并集：CUSTOM(dept_b, dept_ext) ∪ SELF(u_a)
        self.assertEqual(res["union_cs"][0], {dept_b, dept_ext})
        self.assertEqual(res["union_cs"][1], {u_a, u_b, u_ext})
        # 无任何角色 Fail-Closed
        self.assertEqual(res["no_role"][0], set())
        self.assertEqual(res["no_role"][1], set())

    def test_03_role_members_add_list_remove(self):
        role_id = self._create_role("成员管理测试角色", "member_mgr")
        u1 = self._create_user(username="mem_u1", email="mem_u1@example.com")
        u2 = self._create_user(username="mem_u2", email="mem_u2@example.com")

        # 批量添加成员（含重复 ID 去重校验）
        add_resp = self.client.post(
            "/api/v1/role/members/add",
            json={"role_id": role_id, "user_ids": [u1, u2, u1]},
            headers=self.admin_headers,
        )
        self.assertEqual(add_resp.status_code, 200, add_resp.text)
        self.assertEqual(add_resp.json()["data"]["added_count"], 2)

        # 再次添加相同成员幂等不报错
        add_again = self.client.post(
            "/api/v1/role/members/add",
            json={"role_id": role_id, "user_ids": [u1]},
            headers=self.admin_headers,
        )
        self.assertEqual(add_again.status_code, 200)
        self.assertEqual(add_again.json()["data"]["added_count"], 0)

        # 分页查看成员
        list_resp = self.client.get(
            "/api/v1/role/members",
            params={"role_id": role_id, "page": 1, "page_size": 10},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        self.assertEqual(list_resp.json()["total"], 2)
        self.assertEqual({item["id"] for item in list_resp.json()["data"]}, {u1, u2})

        # 批量移除成员
        rem_resp = self.client.post(
            "/api/v1/role/members/remove",
            json={"role_id": role_id, "user_ids": [u1]},
            headers=self.admin_headers,
        )
        self.assertEqual(rem_resp.status_code, 200, rem_resp.text)
        self.assertEqual(rem_resp.json()["data"]["removed_count"], 1)

        list_after = self.client.get(
            "/api/v1/role/members",
            params={"role_id": role_id, "page": 1, "page_size": 10},
            headers=self.admin_headers,
        )
        self.assertEqual(list_after.json()["total"], 1)
        self.assertEqual(list_after.json()["data"][0]["id"], u2)

    def test_04_menu_bind_apis_and_effective_api_cache(self):
        invalidate_permission_cache()

        async def _prepare_records() -> dict[str, int]:
            async with database.AsyncSessionLocal() as session:
                api_pub = Api(
                    path="/api/v1/demo/public",
                    method="GET",
                    summary="公开接口",
                    tags="Demo",
                    is_public=True,
                )
                api_role = Api(
                    path="/api/v1/demo/role_direct",
                    method="GET",
                    summary="角色直绑接口",
                    tags="Demo",
                    is_public=False,
                )
                api_btn1 = Api(
                    path="/api/v1/demo/btn_one",
                    method="POST",
                    summary="按钮接口1",
                    tags="Demo",
                    is_public=False,
                )
                api_btn2 = Api(
                    path="/api/v1/demo/btn_two",
                    method="POST",
                    summary="按钮接口2",
                    tags="Demo",
                    is_public=False,
                )
                session.add_all([api_pub, api_role, api_btn1, api_btn2])
                await session.flush()

                page = await session.scalar(select(Menu).where(Menu.name == "用户管理"))
                assert page is not None
                btn = await session.scalar(select(Menu).where(Menu.perms == "system:user:create"))
                assert btn is not None

                role = Role(name="按钮绑定测试角色", code="btn_bind_role")
                role.menus = [page, btn]
                role.apis = [api_role]
                session.add(role)
                await session.flush()
                await session.commit()

                return {
                    "api_pub_id": api_pub.id,
                    "api_role_id": api_role.id,
                    "api_btn1_id": api_btn1.id,
                    "api_btn2_id": api_btn2.id,
                    "btn_id": btn.id,
                    "role_id": role.id,
                }

        ids = self.client.portal.call(_prepare_records)
        uid = self._create_user(
            username="btn_tester",
            email="btn_tester@example.com",
            role_ids=[ids["role_id"]],
        )

        # 绑定按钮 API 1
        bind1 = self.client.post(
            "/api/v1/menu/bind_apis",
            json={"menu_id": ids["btn_id"], "api_ids": [ids["api_btn1_id"]]},
            headers=self.admin_headers,
        )
        self.assertEqual(bind1.status_code, 200, bind1.text)

        get1 = self.client.get(
            "/api/v1/menu/apis",
            params={"menu_id": ids["btn_id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(get1.status_code, 200, get1.text)
        self.assertEqual(get1.json()["data"]["api_ids"], [ids["api_btn1_id"]])

        async def _fetch_effective() -> set[tuple[str, str]]:
            async with database.AsyncSessionLocal() as session:
                return await get_user_effective_apis(session, uid)

        eff1 = self.client.portal.call(_fetch_effective)
        self.assertIn(("GET", "/api/v1/demo/public"), eff1)
        self.assertIn(("GET", "/api/v1/demo/role_direct"), eff1)
        self.assertIn(("POST", "/api/v1/demo/btn_one"), eff1)
        self.assertNotIn(("POST", "/api/v1/demo/btn_two"), eff1)

        # 覆盖保存按钮 API 2，确认权限缓存自动失效
        bind2 = self.client.post(
            "/api/v1/menu/bind_apis",
            json={"menu_id": ids["btn_id"], "api_ids": [ids["api_btn2_id"]]},
            headers=self.admin_headers,
        )
        self.assertEqual(bind2.status_code, 200, bind2.text)

        eff2 = self.client.portal.call(_fetch_effective)
        self.assertNotIn(("POST", "/api/v1/demo/btn_one"), eff2)
        self.assertIn(("POST", "/api/v1/demo/btn_two"), eff2)

    def test_05_user_batch_protection_csv_import_export_and_preferences(self):
        async def _get_admin_id() -> int:
            async with database.AsyncSessionLocal() as session:
                aid = await session.scalar(select(User.id).where(User.username == "admin"))
                assert aid is not None
                return int(aid)

        admin_id = self.client.portal.call(_get_admin_id)
        su2 = self._create_user(
            username="su_second",
            email="su_second@example.com",
            is_superuser=True,
        )
        normal1 = self._create_user(username="batch_n1", email="batch_n1@example.com")
        normal2 = self._create_user(username="batch_n2", email="batch_n2@example.com")

        # 1) 自我保护：严禁包含当前登录用户
        self_status = self.client.post(
            "/api/v1/user/batch_status",
            json={"user_ids": [admin_id, normal1], "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(self_status.status_code, 400)

        self_del = self.client.post(
            "/api/v1/user/batch_delete",
            json={"user_ids": [admin_id]},
            headers=self.admin_headers,
        )
        self.assertEqual(self_del.status_code, 400)

        # 2) 最后超管保护：通过普通管理员角色（非超管）验证单/多超管批量停用与删除保护
        op_role_id = self._create_role("用户运维角色", "user_ops_role")

        async def _grant_batch_apis() -> None:
            async with database.AsyncSessionLocal() as session:
                role = await session.scalar(select(Role).options(selectinload(Role.apis)).where(Role.id == op_role_id))
                assert role is not None
                for path in ("/api/v1/user/batch_status", "/api/v1/user/batch_delete"):
                    api_obj = await session.scalar(select(Api).where(Api.method == "POST", Api.path == path))
                    if api_obj is None:
                        api_obj = Api(method="POST", path=path, summary=path, tags="User")
                        session.add(api_obj)
                        await session.flush()
                    role.apis.append(api_obj)
                await session.commit()

        self.client.portal.call(_grant_batch_apis)
        self._create_user(
            username="batch_op",
            email="batch_op@example.com",
            role_ids=[op_role_id],
        )
        op_headers = {"token": self._login(self.client, "batch_op", "UserPass!2026")}

        # 存在 admin 与 su2 两个启用超管时，禁止同批全部停用或删除
        all_su_dis = self.client.post(
            "/api/v1/user/batch_status",
            json={"user_ids": [admin_id, su2], "status": CommonStatus.DISABLED.value},
            headers=op_headers,
        )
        self.assertEqual(all_su_dis.status_code, 400)
        all_su_del = self.client.post(
            "/api/v1/user/batch_delete",
            json={"user_ids": [admin_id, su2]},
            headers=op_headers,
        )
        self.assertEqual(all_su_del.status_code, 400)

        # 停用 su2 成功（仍保留 admin 启用）
        disable_su2 = self.client.post(
            "/api/v1/user/batch_status",
            json={"user_ids": [su2], "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(disable_su2.status_code, 200, disable_su2.text)

        # 此时 admin 是唯一启用超管，禁止停用或删除 admin
        last_su_dis = self.client.post(
            "/api/v1/user/batch_status",
            json={"user_ids": [admin_id], "status": CommonStatus.DISABLED.value},
            headers=op_headers,
        )
        self.assertEqual(last_su_dis.status_code, 400)
        last_su_del = self.client.post(
            "/api/v1/user/batch_delete",
            json={"user_ids": [admin_id]},
            headers=op_headers,
        )
        self.assertEqual(last_su_del.status_code, 400)

        # 正常批量启停与批量删除普通用户
        batch_dis = self.client.post(
            "/api/v1/user/batch_status",
            json={"user_ids": [normal1, normal2], "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(batch_dis.status_code, 200, batch_dis.text)
        batch_del = self.client.post(
            "/api/v1/user/batch_delete",
            json={"user_ids": [normal1, normal2]},
            headers=self.admin_headers,
        )
        self.assertEqual(batch_del.status_code, 200, batch_del.text)

        # 3) 下载 CSV 导入模板
        tpl_resp = self.client.get("/api/v1/user/import_template", headers=self.admin_headers)
        self.assertEqual(tpl_resp.status_code, 200)
        self.assertTrue(tpl_resp.content.startswith(b"\xef\xbb\xbf"))
        tpl_header = tpl_resp.content.decode("utf-8-sig").strip().split(",")
        self.assertEqual(
            tpl_header,
            [
                "username",
                "alias",
                "nickname",
                "email",
                "phone",
                "sex",
                "dept_name",
                "post_codes",
                "role_names",
                "password",
            ],
        )

        # 4) 准备部门、岗位、角色并执行 CSV 导入（含合法行与多类错误行）
        dept_imp = self._create_dept("导入测试部")
        post_code = "imp_post_01"
        post_resp = self.client.post(
            "/api/v1/post/create",
            json={"code": post_code, "name": "导入测试岗位"},
            headers=self.admin_headers,
        )
        self.assertEqual(post_resp.status_code, 200)

        csv_text = "\n".join(
            [
                "username,alias,nickname,email,phone,sex,dept_name,post_codes,role_names,password",
                f"imp_ok_1,张三,小张,imp_ok_1@example.com,13800001111,男,导入测试部,{post_code},普通用户,InitPass!123",
                f"imp_ok_1,重复行,重复,imp_dup@example.com,13800001112,1,导入测试部,{post_code},普通用户,InitPass!123",
                f"imp_bad_dept,李四,小李,imp_bad_dept@example.com,13800001113,2,不存在部门,{post_code},普通用户,InitPass!123",
                "imp_bad_email,王五,小王,not-an-email,13800001114,0,,not_exist_post,普通用户,InitPass!123",
            ]
        )
        imp_resp = self.client.post(
            "/api/v1/user/import",
            files={"file": ("users.csv", csv_text.encode("utf-8-sig"), "text/csv")},
            headers=self.admin_headers,
        )
        self.assertEqual(imp_resp.status_code, 200, imp_resp.text)
        imp_data = imp_resp.json()["data"]
        self.assertEqual(imp_data["total"], 4)
        self.assertEqual(imp_data["success_count"], 1)
        self.assertEqual(imp_data["fail_count"], 3)
        self.assertEqual([err["row"] for err in imp_data["errors"]], [3, 4, 5])

        # 验证导入用户 must_change_password=True 且成功绑定部门/岗位/角色
        async def _check_imported_user() -> None:
            async with database.AsyncSessionLocal() as session:
                u = await session.scalar(
                    select(User)
                    .options(selectinload(User.posts), selectinload(User.roles))
                    .where(User.username == "imp_ok_1", User.deleted_at.is_(None))
                )
                assert u is not None
                assert u.must_change_password is True
                assert u.dept_id == dept_imp
                assert [p.code for p in u.posts] == [post_code]
                assert [r.name for r in u.roles] == ["普通用户"]

        self.client.portal.call(_check_imported_user)

        # 5) 导出用户 CSV（验证含部门名/岗位名/角色名/状态文本，且受数据权限过滤）
        exp_admin = self.client.get(
            "/api/v1/user/export",
            params={"username": "imp_ok_1"},
            headers=self.admin_headers,
        )
        self.assertEqual(exp_admin.status_code, 200)
        self.assertTrue(exp_admin.content.startswith(b"\xef\xbb\xbf"))
        exp_rows = list(csv.reader(io.StringIO(exp_admin.content.decode("utf-8-sig"))))
        self.assertEqual(len(exp_rows), 2)
        self.assertIn("导入测试部", exp_rows[1])
        self.assertIn("导入测试岗位", exp_rows[1])
        self.assertIn("普通用户", exp_rows[1])
        self.assertIn("正常", exp_rows[1])

        # 受 DEPT 数据权限限制的用户导出只能看到自己部门的成员
        role_dept_only = self._create_role("仅本部门导出角色", "export_dept_only", DataScope.DEPT.value)
        dept_other = self._create_dept("另一独立部门")
        self._create_user(
            username="scoped_exporter",
            email="scoped_exporter@example.com",
            dept_id=dept_other,
            role_ids=[role_dept_only],
        )

        # 为测试 scoped_exporter 调用 /api/v1/user/export，需给其角色授权该 API
        async def _grant_export_api() -> None:
            async with database.AsyncSessionLocal() as session:
                role = await session.scalar(
                    select(Role).options(selectinload(Role.apis)).where(Role.id == role_dept_only)
                )
                assert role is not None
                export_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/export")
                )
                if export_api is None:
                    export_api = Api(
                        method="GET",
                        path="/api/v1/user/export",
                        summary="导出用户列表CSV",
                        tags="User",
                    )
                    session.add(export_api)
                    await session.flush()
                role.apis = [export_api]
                await session.commit()

        self.client.portal.call(_grant_export_api)
        scoped_token = self._login(self.client, "scoped_exporter", "UserPass!2026")
        exp_scoped = self.client.get("/api/v1/user/export", headers={"token": scoped_token})
        self.assertEqual(exp_scoped.status_code, 200, exp_scoped.text)
        scoped_rows = list(csv.reader(io.StringIO(exp_scoped.content.decode("utf-8-sig"))))
        exported_usernames = {row[1] for row in scoped_rows[1:]}
        self.assertEqual(exported_usernames, {"scoped_exporter"})

        # 6) 个人偏好读写（DependAuth，无需额外权限）
        pref_get0 = self.client.get("/api/v1/user/preferences", headers={"token": scoped_token})
        self.assertEqual(pref_get0.status_code, 200, pref_get0.text)
        self.assertEqual(pref_get0.json()["data"], {})

        pref_save = self.client.post(
            "/api/v1/user/preferences",
            json={"theme": "dark", "locale": "zh-CN", "layout": "side"},
            headers={"token": scoped_token},
        )
        self.assertEqual(pref_save.status_code, 200, pref_save.text)

        pref_merge = self.client.post(
            "/api/v1/user/preferences",
            json={"locale": "en-US"},
            headers={"token": scoped_token},
        )
        self.assertEqual(pref_merge.status_code, 200, pref_merge.text)
        self.assertEqual(
            pref_merge.json()["data"],
            {"theme": "dark", "locale": "en-US", "layout": "side"},
        )

        pref_get1 = self.client.get("/api/v1/user/preferences", headers={"token": scoped_token})
        self.assertEqual(pref_get1.status_code, 200)
        self.assertEqual(
            pref_get1.json()["data"],
            {"theme": "dark", "locale": "en-US", "layout": "side"},
        )

    def test_06_user_list_sensitive_field_masking_and_permission(self):
        # 1) 脱敏工具函数单元测试
        self.assertEqual(mask_phone("13812345678"), "138****5678")
        self.assertEqual(mask_phone("12345678"), "12****78")
        self.assertIsNone(mask_phone(None))
        self.assertEqual(mask_phone(""), "")
        self.assertEqual(mask_email("alice@example.com"), "a***@example.com")
        self.assertIsNone(mask_email(None))

        # 2) 创建目标用户（含完整手机号与邮箱）以及观察者角色
        self._create_user(
            username="mask_target_u",
            email="mask_target@example.com",
            phone="13812345678",
        )
        viewer_role_id = self._create_role("用户列表查看角色", "user_list_viewer", DataScope.ALL.value)

        async def _grant_user_list_api() -> int:
            async with database.AsyncSessionLocal() as session:
                role = await session.scalar(
                    select(Role).options(selectinload(Role.apis)).where(Role.id == viewer_role_id)
                )
                assert role is not None
                list_api = await session.scalar(select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/list"))
                assert list_api is not None
                role.apis = [list_api]
                sensitive_menu = await session.scalar(select(Menu).where(Menu.perms == "system:user:sensitive"))
                assert sensitive_menu is not None
                await session.commit()
                return int(sensitive_menu.id)

        sensitive_menu_id = self.client.portal.call(_grant_user_list_api)
        self._create_user(
            username="mask_viewer_u",
            email="mask_viewer@example.com",
            phone="13900001111",
            role_ids=[viewer_role_id],
        )
        viewer_token = self._login(self.client, "mask_viewer_u", "UserPass!2026")
        viewer_headers = {"token": viewer_token}

        # 3) 超管查询保持明文
        su_resp = self.client.get(
            "/api/v1/user/list",
            params={"username": "mask_target_u"},
            headers=self.admin_headers,
        )
        self.assertEqual(su_resp.status_code, 200, su_resp.text)
        self.assertEqual(su_resp.json()["data"][0]["phone"], "13812345678")
        self.assertEqual(su_resp.json()["data"][0]["email"], "mask_target@example.com")

        # 4) 无 system:user:sensitive 权限的普通角色返回脱敏值
        masked_resp = self.client.get(
            "/api/v1/user/list",
            params={"username": "mask_target_u"},
            headers=viewer_headers,
        )
        self.assertEqual(masked_resp.status_code, 200, masked_resp.text)
        self.assertEqual(masked_resp.json()["data"][0]["phone"], "138****5678")
        self.assertEqual(masked_resp.json()["data"][0]["email"], "m***@example.com")

        # 5) 授予 system:user:sensitive 按钮权限后返回明文
        async def _set_sensitive_perm(*, enabled: bool, menu_status: int = CommonStatus.NORMAL.value) -> None:
            async with database.AsyncSessionLocal() as session:
                role = await session.scalar(
                    select(Role).options(selectinload(Role.menus)).where(Role.id == viewer_role_id)
                )
                assert role is not None
                menu = await session.scalar(select(Menu).where(Menu.id == sensitive_menu_id))
                assert menu is not None
                menu.status = menu_status
                role.menus = [menu] if enabled else []
                await session.commit()

        self.client.portal.call(lambda: _set_sensitive_perm(enabled=True, menu_status=CommonStatus.NORMAL.value))
        plain_resp = self.client.get(
            "/api/v1/user/list",
            params={"username": "mask_target_u"},
            headers=viewer_headers,
        )
        self.assertEqual(plain_resp.status_code, 200, plain_resp.text)
        self.assertEqual(plain_resp.json()["data"][0]["phone"], "13812345678")
        self.assertEqual(plain_resp.json()["data"][0]["email"], "mask_target@example.com")

        # 6) 控件菜单被停用（status=1）时回退为脱敏，测试后恢复正常状态
        try:
            self.client.portal.call(lambda: _set_sensitive_perm(enabled=True, menu_status=CommonStatus.DISABLED.value))
            disabled_resp = self.client.get(
                "/api/v1/user/list",
                params={"username": "mask_target_u"},
                headers=viewer_headers,
            )
            self.assertEqual(disabled_resp.status_code, 200, disabled_resp.text)
            self.assertEqual(disabled_resp.json()["data"][0]["phone"], "138****5678")
            self.assertEqual(disabled_resp.json()["data"][0]["email"], "m***@example.com")
        finally:
            self.client.portal.call(lambda: _set_sensitive_perm(enabled=False, menu_status=CommonStatus.NORMAL.value))
