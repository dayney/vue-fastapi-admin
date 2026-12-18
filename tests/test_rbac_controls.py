import unittest
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import app
from app.core import database
from app.core.cache import LocalCache
from app.core.data_scope import invalidate_permission_cache
from app.core.exceptions import flush_pending_error_logs
from app.core.middlewares import flush_pending_audit_logs
from app.models.admin import Api, AuditLog, Dept, DeptClosure, Menu, Role, User
from app.models.enums import CommonStatus
from app.models.log import ErrorLog
from app.seeds.menu_seed import DEFAULT_PAGE_CONTROLS, SYSTEM_PAGES
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


def _flatten_nodes(tree: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """深度优先展开菜单树节点。"""
    nodes: list[dict[str, Any]] = []
    for node in tree:
        nodes.append(node)
        children = node.get("children") or []
        if children:
            nodes.extend(_flatten_nodes(children))
    return nodes


def _find_node_by_name(tree: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """在菜单树中按名称查找节点，未找到时直接抛 AssertionError。"""
    for node in _flatten_nodes(tree):
        if node["name"] == name:
            return node
    raise AssertionError(f"未在菜单树中找到节点: {name}")


class TestRbacControlsAndRegression(unittest.TestCase):
    """覆盖菜单按钮/页签控件、RBAC 原子授权、安全保护策略、链路追踪及存量修复回归测试。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        cls._client_cm = TestClient(app)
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

    def _get_menu_tree(self, *, include_controls: bool | None = None, headers: dict[str, str] | None = None) -> list:
        params = {} if include_controls is None else {"include_controls": include_controls}
        resp = self.client.get(
            "/api/v1/menu/list",
            params=params,
            headers=headers or self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()["data"]

    def _create_menu(self, payload: dict[str, Any]) -> Any:
        return self.client.post("/api/v1/menu/create", json=payload, headers=self.admin_headers)

    def _update_menu(self, payload: dict[str, Any]) -> Any:
        return self.client.post("/api/v1/menu/update", json=payload, headers=self.admin_headers)

    def _delete_menu(self, menu_id: int) -> Any:
        return self.client.delete("/api/v1/menu/delete", params={"id": menu_id}, headers=self.admin_headers)

    def _create_role(self, name: str, desc: str = "", code: str | None = None) -> int:
        payload: dict[str, Any] = {"name": name, "desc": desc}
        if code is not None:
            payload["code"] = code
        resp = self.client.post(
            "/api/v1/role/create",
            json=payload,
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        list_resp = self.client.get(
            "/api/v1/role/list",
            params={"page": 1, "page_size": 50, "role_name": name},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        matches = [item for item in list_resp.json()["data"] if item["name"] == name]
        self.assertEqual(len(matches), 1, list_resp.text)
        return int(matches[0]["id"])

    def _create_user(
        self,
        *,
        username: str,
        email: str,
        password: str = "User123!@#",
        role_ids: list[int] | None = None,
        dept_id: int | None = None,
        is_superuser: bool = False,
    ) -> int:
        resp = self.client.post(
            "/api/v1/user/create",
            json={
                "username": username,
                "email": email,
                "password": password,
                "status": CommonStatus.NORMAL.value,
                "is_superuser": is_superuser,
                "role_ids": role_ids or [],
                "dept_id": dept_id,
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        list_resp = self.client.get(
            "/api/v1/user/list",
            params={"page": 1, "page_size": 50, "username": username},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        matches = [item for item in list_resp.json()["data"] if item["username"] == username]
        self.assertEqual(len(matches), 1, list_resp.text)
        return int(matches[0]["id"])

    def _create_dept(self, name: str, parent_id: int = 0, sort: int = 0, desc: str = "") -> int:
        resp = self.client.post(
            "/api/v1/dept/create",
            json={"name": name, "parent_id": parent_id, "sort": sort, "desc": desc},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def fetch_dept_id() -> int:
            async with database.AsyncSessionLocal() as session:
                dept_id = await session.scalar(select(Dept.id).where(Dept.name == name, Dept.deleted_at.is_(None)))
                assert dept_id is not None
                return int(dept_id)

        return self.client.portal.call(fetch_dept_id)

    def test_01_menu_list_controls_visibility_and_counts(self):
        # 默认 include_controls=false 仅返回 catalog 与 menu，并携带准确控件计数
        default_tree = self._get_menu_tree()
        default_nodes = _flatten_nodes(default_tree)
        self.assertTrue(all(node["menu_type"] in ("catalog", "menu") for node in default_nodes))

        sys_catalog = _find_node_by_name(default_tree, "系统管理")
        self.assertEqual(len(sys_catalog["children"]), len(SYSTEM_PAGES))
        for spec in SYSTEM_PAGES:
            expected_btn = sum(
                1 for ctrl in DEFAULT_PAGE_CONTROLS if ctrl.page_key == spec.key and ctrl.menu_type.value == "button"
            )
            expected_tab = sum(
                1 for ctrl in DEFAULT_PAGE_CONTROLS if ctrl.page_key == spec.key and ctrl.menu_type.value == "tab"
            )
            node = _find_node_by_name(default_tree, spec.name)
            self.assertEqual(node["component"], spec.component)
            self.assertEqual(node["button_count"], expected_btn, spec.name)
            self.assertEqual(node["tab_count"], expected_tab, spec.name)

        # include_controls=true 返回包含 button/tab 的完整树
        full_tree = self._get_menu_tree(include_controls=True)
        full_nodes = _flatten_nodes(full_tree)
        buttons = [n for n in full_nodes if n["menu_type"] == "button"]
        tabs = [n for n in full_nodes if n["menu_type"] == "tab"]
        self.assertEqual(len(buttons), sum(1 for c in DEFAULT_PAGE_CONTROLS if c.menu_type.value == "button"))
        self.assertEqual(len(tabs), sum(1 for c in DEFAULT_PAGE_CONTROLS if c.menu_type.value == "tab"))

        role_page = _find_node_by_name(full_tree, "角色管理")
        self.assertEqual(len([c for c in role_page["children"] if c["menu_type"] == "button"]), 4)
        self.assertEqual(len([c for c in role_page["children"] if c["menu_type"] == "tab"]), 2)

    def test_02_menu_controls_and_get(self):
        full_tree = self._get_menu_tree(include_controls=True)
        catalog_node = _find_node_by_name(full_tree, "系统管理")
        role_page = _find_node_by_name(full_tree, "角色管理")
        button_node = next(c for c in role_page["children"] if c["menu_type"] == "button")
        tab_node = next(c for c in role_page["children"] if c["menu_type"] == "tab")

        # 合法页面返回 page、buttons、tabs，且严格按 (sort, id) 升序
        resp_controls = self.client.get(
            "/api/v1/menu/controls",
            params={"menu_id": role_page["id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_controls.status_code, 200, resp_controls.text)
        controls_data = resp_controls.json()["data"]
        self.assertEqual(controls_data["page"]["id"], role_page["id"])
        self.assertEqual(len(controls_data["buttons"]), 4)
        self.assertEqual(len(controls_data["tabs"]), 2)
        btn_keys = [(item["sort"], item["id"]) for item in controls_data["buttons"]]
        tab_keys = [(item["sort"], item["id"]) for item in controls_data["tabs"]]
        self.assertEqual(btn_keys, sorted(btn_keys))
        self.assertEqual(tab_keys, sorted(tab_keys))
        self.assertEqual(
            [item["perms"] for item in controls_data["tabs"]],
            ["system:role:tab:menu", "system:role:tab:api"],
        )

        # 验证同 sort 下按 id 升序排列（创建同 sort 两个按钮，随后清理）
        self.assertEqual(
            self._create_menu(
                {
                    "menu_type": "button",
                    "name": "同序按钮A",
                    "perms": "test:sort:btn_a",
                    "parent_id": role_page["id"],
                    "sort": 99,
                }
            ).status_code,
            200,
        )
        self.assertEqual(
            self._create_menu(
                {
                    "menu_type": "button",
                    "name": "同序按钮B",
                    "perms": "test:sort:btn_b",
                    "parent_id": role_page["id"],
                    "sort": 99,
                }
            ).status_code,
            200,
        )
        sorted_btns = self.client.get(
            "/api/v1/menu/controls",
            params={"menu_id": role_page["id"]},
            headers=self.admin_headers,
        ).json()["data"]["buttons"]
        sort_pair = [b for b in sorted_btns if b["sort"] == 99]
        try:
            self.assertEqual([b["perms"] for b in sort_pair], ["test:sort:btn_a", "test:sort:btn_b"])
            self.assertLess(sort_pair[0]["id"], sort_pair[1]["id"])
        finally:
            for item in sort_pair:
                self._delete_menu(item["id"])

        # 非 menu 节点与不存在 ID 返回 400
        for bad_id in (catalog_node["id"], button_node["id"], tab_node["id"], 999999):
            bad_resp = self.client.get(
                "/api/v1/menu/controls",
                params={"menu_id": bad_id},
                headers=self.admin_headers,
            )
            self.assertEqual(bad_resp.status_code, 400, f"menu_id={bad_id}: {bad_resp.text}")

        # /menu/get 正确返回 ORM 序列化字典
        resp_get = self.client.get(
            "/api/v1/menu/get",
            params={"menu_id": role_page["id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_get.status_code, 200, resp_get.text)
        get_data = resp_get.json()["data"]
        self.assertIsInstance(get_data, dict)
        self.assertEqual(get_data["id"], role_page["id"])
        self.assertEqual(get_data["name"], "角色管理")
        self.assertEqual(get_data["menu_type"], "menu")

    def test_03_menu_fail_fast_negative_interceptions(self):
        # 准备独立的测试目录、测试页面与测试控件，验证后清理
        resp_cat = self._create_menu(
            {
                "menu_type": "catalog",
                "name": "测试校验目录",
                "path": "/test-guard",
                "sort": 99,
                "parent_id": 0,
                "component": "Layout",
            }
        )
        self.assertEqual(resp_cat.status_code, 200, resp_cat.text)
        cat_node = _find_node_by_name(self._get_menu_tree(), "测试校验目录")

        resp_page = self._create_menu(
            {
                "menu_type": "menu",
                "name": "测试校验页面",
                "path": "guard-page",
                "sort": 1,
                "parent_id": cat_node["id"],
                "component": "/test/guard",
            }
        )
        self.assertEqual(resp_page.status_code, 200, resp_page.text)
        page_node = _find_node_by_name(self._get_menu_tree(), "测试校验页面")

        self.assertEqual(
            self._create_menu(
                {
                    "menu_type": "button",
                    "name": "校验按钮",
                    "perms": "test:guard:btn",
                    "parent_id": page_node["id"],
                    "sort": 1,
                }
            ).status_code,
            200,
        )
        self.assertEqual(
            self._create_menu(
                {
                    "menu_type": "tab",
                    "name": "校验页签",
                    "perms": "test:guard:tab",
                    "parent_id": page_node["id"],
                    "sort": 2,
                }
            ).status_code,
            200,
        )

        controls_resp = self.client.get(
            "/api/v1/menu/controls",
            params={"menu_id": page_node["id"]},
            headers=self.admin_headers,
        ).json()["data"]
        btn_id = controls_resp["buttons"][0]["id"]
        tab_id = controls_resp["tabs"][0]["id"]

        try:
            # 1) 挂载位置非法拦截：catalog / button / tab 下挂 button/tab 返回 400
            for ctrl_type in ("button", "tab"):
                for invalid_parent in (cat_node["id"], btn_id, tab_id):
                    r = self._create_menu(
                        {
                            "menu_type": ctrl_type,
                            "name": f"非法挂载-{ctrl_type}",
                            "perms": f"test:bad:{ctrl_type}_{invalid_parent}",
                            "parent_id": invalid_parent,
                            "sort": 1,
                        }
                    )
                    self.assertEqual(r.status_code, 400, f"parent={invalid_parent}: {r.text}")

                # parent_id=0：create 触发 Pydantic 422 拦截，update 触发 Controller 400 拦截
                r_root_create = self._create_menu(
                    {
                        "menu_type": ctrl_type,
                        "name": f"根挂-{ctrl_type}",
                        "perms": f"test:root:{ctrl_type}",
                        "parent_id": 0,
                        "sort": 1,
                    }
                )
                self.assertIn(r_root_create.status_code, (400, 422), r_root_create.text)

            self.assertEqual(self._update_menu({"id": btn_id, "parent_id": 0}).status_code, 400)
            self.assertEqual(self._update_menu({"id": tab_id, "parent_id": 0}).status_code, 400)

            # 2) perms 缺失、格式非法、重复拦截
            for ctrl_type in ("button", "tab"):
                r_missing = self._create_menu(
                    {
                        "menu_type": ctrl_type,
                        "name": "缺少perms",
                        "parent_id": page_node["id"],
                        "sort": 9,
                    }
                )
                self.assertIn(r_missing.status_code, (400, 422), r_missing.text)

                for bad_perm in ("invalid", "Test:bad:perm", "1bad:perm", "sys:user:A"):
                    r_bad_fmt = self._create_menu(
                        {
                            "menu_type": ctrl_type,
                            "name": "格式非法",
                            "perms": bad_perm,
                            "parent_id": page_node["id"],
                            "sort": 9,
                        }
                    )
                    self.assertIn(r_bad_fmt.status_code, (400, 422), f"perm={bad_perm}: {r_bad_fmt.text}")

                r_dup = self._create_menu(
                    {
                        "menu_type": ctrl_type,
                        "name": "重复perms",
                        "perms": "system:user:create",
                        "parent_id": page_node["id"],
                        "sort": 9,
                    }
                )
                self.assertEqual(r_dup.status_code, 400, r_dup.text)

            self.assertEqual(self._update_menu({"id": btn_id, "perms": ""}).status_code, 400)
            self.assertEqual(self._update_menu({"id": tab_id, "perms": "test:guard:btn"}).status_code, 400)

            # 3) 存在子控件的 menu 降级为 button/tab → 400；直接删除 → 400
            for target_type in ("button", "tab"):
                r_downgrade = self._update_menu(
                    {
                        "id": page_node["id"],
                        "menu_type": target_type,
                        "perms": f"test:downgrade:{target_type}",
                    }
                )
                self.assertEqual(r_downgrade.status_code, 400, r_downgrade.text)

            r_delete_parent = self._delete_menu(page_node["id"])
            self.assertEqual(r_delete_parent.status_code, 400, r_delete_parent.text)
            self.assertEqual(r_delete_parent.json()["code"], 400)

            self.assertEqual(
                self.client.get(
                    "/api/v1/menu/get",
                    params={"menu_id": page_node["id"]},
                    headers=self.admin_headers,
                ).status_code,
                200,
            )
        finally:
            self._delete_menu(btn_id)
            self._delete_menu(tab_id)
            self._delete_menu(page_node["id"])
            self._delete_menu(cat_node["id"])

    def test_04_role_authorized_atomicity(self):
        role_id = self._create_role("原子校验测试角色", "用于验证授权原子性")
        full_tree = self._get_menu_tree(include_controls=True)
        sys_catalog = _find_node_by_name(full_tree, "系统管理")
        user_page = _find_node_by_name(full_tree, "用户管理")
        user_create_btn = next(c for c in user_page["children"] if c["perms"] == "system:user:create")

        baseline_menu_ids = sorted([sys_catalog["id"], user_page["id"], user_create_btn["id"]])
        baseline_apis = [{"method": "GET", "path": "/api/v1/user/list"}]
        resp_ok = self.client.post(
            "/api/v1/role/authorized",
            json={"id": role_id, "menu_ids": baseline_menu_ids, "api_infos": baseline_apis},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_ok.status_code, 200, resp_ok.text)

        def snapshot_role_permissions() -> tuple[list[int], list[tuple[str, str]]]:
            async def _read() -> tuple[list[int], list[tuple[str, str]]]:
                async with database.AsyncSessionLocal() as session:
                    role_obj = await session.scalar(
                        select(Role)
                        .options(selectinload(Role.menus), selectinload(Role.apis))
                        .where(Role.id == role_id)
                    )
                    assert role_obj is not None
                    m_ids = sorted(m.id for m in role_obj.menus)
                    a_pairs = sorted((a.method, a.path) for a in role_obj.apis)
                    return m_ids, a_pairs

            return self.client.portal.call(_read)

        expected_menus, expected_apis = snapshot_role_permissions()
        self.assertEqual(expected_menus, baseline_menu_ids)
        self.assertEqual(expected_apis, [("GET", "/api/v1/user/list")])

        # 1) 传入不存在的 menu_id → 400 且原权限不变
        resp_missing_menu = self.client.post(
            "/api/v1/role/authorized",
            json={"id": role_id, "menu_ids": [sys_catalog["id"], 999999], "api_infos": []},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_missing_menu.status_code, 400, resp_missing_menu.text)
        self.assertEqual(snapshot_role_permissions(), (expected_menus, expected_apis))

        # 2) 传入子控件 ID 但缺少父页面 ID → 400 且原权限不变
        resp_orphan_ctrl = self.client.post(
            "/api/v1/role/authorized",
            json={"id": role_id, "menu_ids": [sys_catalog["id"], user_create_btn["id"]], "api_infos": []},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_orphan_ctrl.status_code, 400, resp_orphan_ctrl.text)
        self.assertEqual(snapshot_role_permissions(), (expected_menus, expected_apis))

        # 3) 传入子页面 ID 但缺少父目录 ID → 400 且原权限不变
        resp_orphan_page = self.client.post(
            "/api/v1/role/authorized",
            json={"id": role_id, "menu_ids": [user_page["id"], user_create_btn["id"]], "api_infos": []},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_orphan_page.status_code, 400, resp_orphan_page.text)
        self.assertEqual(snapshot_role_permissions(), (expected_menus, expected_apis))

        # 4) 传入不存在的 api_infos → 400 且原权限不变
        resp_missing_api = self.client.post(
            "/api/v1/role/authorized",
            json={
                "id": role_id,
                "menu_ids": [],
                "api_infos": [{"method": "POST", "path": "/api/v1/not-exist"}],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_missing_api.status_code, 400, resp_missing_api.text)
        self.assertEqual(snapshot_role_permissions(), (expected_menus, expected_apis))

    def test_05_usermenu_userperms_and_depend_permission_isolation(self):
        # 1) 超管下发检查：usermenu 无 button/tab 且同级按 sort 升序；userperms 返回全部 perms
        admin_menu_resp = self.client.get("/api/v1/base/usermenu", headers=self.admin_headers)
        self.assertEqual(admin_menu_resp.status_code, 200, admin_menu_resp.text)
        admin_tree = admin_menu_resp.json()["data"]
        self._assert_tree_only_menus_and_ordered(admin_tree)

        admin_perms_resp = self.client.get("/api/v1/base/userperms", headers=self.admin_headers)
        self.assertEqual(admin_perms_resp.status_code, 200, admin_perms_resp.text)
        admin_perms = admin_perms_resp.json()["data"]
        self.assertEqual(len(admin_perms), len(DEFAULT_PAGE_CONTROLS))
        self.assertIn("system:role:tab:menu", admin_perms)
        self.assertIn("system:role:tab:api", admin_perms)

        # 2) 内置普通用户角色：usermenu 仅 catalog/menu 且有序；userperms 为 []
        role_list = self.client.get(
            "/api/v1/role/list",
            params={"page": 1, "page_size": 20, "role_name": "普通用户"},
            headers=self.admin_headers,
        ).json()["data"]
        normal_role_id = next(r["id"] for r in role_list if r["name"] == "普通用户")
        self._create_user(
            username="normal_plain_user",
            email="normal_plain@example.com",
            role_ids=[normal_role_id],
        )
        normal_headers = {"token": self._login(self.client, "normal_plain_user", "User123!@#")}

        normal_menu_resp = self.client.get("/api/v1/base/usermenu", headers=normal_headers)
        self.assertEqual(normal_menu_resp.status_code, 200, normal_menu_resp.text)
        self._assert_tree_only_menus_and_ordered(normal_menu_resp.json()["data"])

        normal_perms_resp = self.client.get("/api/v1/base/userperms", headers=normal_headers)
        self.assertEqual(normal_perms_resp.status_code, 200, normal_perms_resp.text)
        self.assertEqual(normal_perms_resp.json()["data"], [])

        # 3) 测试角色授予指定页面与部分 button+tab，但未授予对应后端 API → DependPermission 正交隔离返回 403
        full_tree = self._get_menu_tree(include_controls=True)
        sys_catalog = _find_node_by_name(full_tree, "系统管理")
        user_page = _find_node_by_name(full_tree, "用户管理")
        role_page = _find_node_by_name(full_tree, "角色管理")

        user_create_btn = next(c for c in user_page["children"] if c["perms"] == "system:user:create")
        role_create_btn = next(c for c in role_page["children"] if c["perms"] == "system:role:create")
        role_menu_tab = next(c for c in role_page["children"] if c["perms"] == "system:role:tab:menu")

        ortho_role_id = self._create_role("正交隔离测试角色")
        auth_resp = self.client.post(
            "/api/v1/role/authorized",
            json={
                "id": ortho_role_id,
                "menu_ids": [
                    sys_catalog["id"],
                    user_page["id"],
                    role_page["id"],
                    user_create_btn["id"],
                    role_create_btn["id"],
                    role_menu_tab["id"],
                ],
                "api_infos": [{"method": "GET", "path": "/api/v1/base/userinfo"}],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(auth_resp.status_code, 200, auth_resp.text)

        self._create_user(
            username="ortho_user",
            email="ortho_user@example.com",
            role_ids=[ortho_role_id],
        )
        ortho_headers = {"token": self._login(self.client, "ortho_user", "User123!@#")}

        ortho_perms = self.client.get("/api/v1/base/userperms", headers=ortho_headers).json()["data"]
        self.assertEqual(
            ortho_perms,
            sorted(["system:user:create", "system:role:create", "system:role:tab:menu"]),
        )
        self._assert_tree_only_menus_and_ordered(
            self.client.get("/api/v1/base/usermenu", headers=ortho_headers).json()["data"]
        )

        resp_list_user_403 = self.client.get("/api/v1/user/list", headers=ortho_headers)
        self.assertEqual(resp_list_user_403.status_code, 403, resp_list_user_403.text)

        resp_create_user_403 = self.client.post(
            "/api/v1/user/create",
            json={"username": "should_fail", "email": "sf@example.com", "password": "123"},
            headers=ortho_headers,
        )
        self.assertEqual(resp_create_user_403.status_code, 403, resp_create_user_403.text)

        resp_create_role_403 = self.client.post(
            "/api/v1/role/create",
            json={"name": "should_fail_role", "desc": ""},
            headers=ortho_headers,
        )
        self.assertEqual(resp_create_role_403.status_code, 403, resp_create_role_403.text)

    def _assert_tree_only_menus_and_ordered(self, nodes: list[dict[str, Any]]) -> None:
        sorts = [node["sort"] for node in nodes]
        self.assertEqual(sorts, sorted(sorts), f"同级菜单未按 sort 排序: {sorts}")
        for node in nodes:
            self.assertIn(node["menu_type"], ("catalog", "menu"))
            children = node.get("children") or []
            if children:
                self._assert_tree_only_menus_and_ordered(children)

    def test_06_user_list_dept_regression(self):
        valid_dept_id = self._create_dept("回归正常部门")
        role_list = self.client.get("/api/v1/role/list", headers=self.admin_headers).json()["data"]
        any_role_id = role_list[0]["id"]

        self._create_user(
            username="reg_user_valid_dept",
            email="reg_valid@example.com",
            role_ids=[any_role_id],
            dept_id=valid_dept_id,
        )
        self._create_user(
            username="reg_user_zero_dept",
            email="reg_zero@example.com",
            role_ids=[any_role_id],
            dept_id=0,
        )
        # 不存在的部门 ID 在创建时被外键校验逻辑直接拒绝
        resp_bad_dept = self.client.post(
            "/api/v1/user/create",
            json={
                "username": "reg_user_bad_dept",
                "email": "reg_bad@example.com",
                "password": "User123!@#",
                "role_ids": [any_role_id],
                "dept_id": 888888,
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_bad_dept.status_code, 400, resp_bad_dept.text)

        resp = self.client.get(
            "/api/v1/user/list",
            params={"page": 1, "page_size": 100},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        by_name = {item["username"]: item for item in resp.json()["data"]}

        for uname in ("reg_user_valid_dept", "reg_user_zero_dept"):
            self.assertIn(uname, by_name)
            self.assertNotIn("password", by_name[uname])
            self.assertIsInstance(by_name[uname]["roles"], list)
            self.assertEqual(len(by_name[uname]["roles"]), 1)

        self.assertEqual(by_name["reg_user_valid_dept"]["dept"]["id"], valid_dept_id)
        self.assertEqual(by_name["reg_user_valid_dept"]["dept"]["name"], "回归正常部门")
        self.assertEqual(by_name["reg_user_zero_dept"]["dept"], {})

    def test_07_dept_update_closure_and_cycle_guard(self):
        root_a = self._create_dept("部门树根A")
        child_b = self._create_dept("部门子B", parent_id=root_a)
        grandchild_c = self._create_dept("部门孙C", parent_id=child_b)
        root_x = self._create_dept("部门树根X")

        # 不可设自身或子孙或不存在节点为父部门
        for bad_parent in (child_b, grandchild_c, 999999):
            r_bad = self.client.post(
                "/api/v1/dept/update",
                json={"id": child_b, "name": "部门子B", "parent_id": bad_parent, "sort": 0, "desc": ""},
                headers=self.admin_headers,
            )
            self.assertEqual(r_bad.status_code, 400, f"bad_parent={bad_parent}: {r_bad.text}")

        # 将 child_b 迁移至 root_x 下，验证整棵子树闭包重建正确
        r_move = self.client.post(
            "/api/v1/dept/update",
            json={"id": child_b, "name": "部门子B-迁移", "parent_id": root_x, "sort": 1, "desc": "moved"},
            headers=self.admin_headers,
        )
        self.assertEqual(r_move.status_code, 200, r_move.text)

        async def fetch_closures() -> dict[str, set[tuple[int, int, int]]]:
            async with database.AsyncSessionLocal() as session:
                all_rows = (await session.scalars(select(DeptClosure))).all()
                tuples = {(row.ancestor, row.descendant, row.level) for row in all_rows}
                b_anc = {(a, d, lv) for (a, d, lv) in tuples if d == child_b}
                c_anc = {(a, d, lv) for (a, d, lv) in tuples if d == grandchild_c}
                a_desc = {(a, d, lv) for (a, d, lv) in tuples if a == root_a}
                x_desc = {(a, d, lv) for (a, d, lv) in tuples if a == root_x}
                return {"b_anc": b_anc, "c_anc": c_anc, "a_desc": a_desc, "x_desc": x_desc}

        closures = self.client.portal.call(fetch_closures)
        self.assertEqual(closures["b_anc"], {(root_x, child_b, 1), (child_b, child_b, 0)})
        self.assertEqual(
            closures["c_anc"],
            {(root_x, grandchild_c, 2), (child_b, grandchild_c, 1), (grandchild_c, grandchild_c, 0)},
        )
        self.assertEqual(closures["a_desc"], {(root_a, root_a, 0)})
        self.assertEqual(
            closures["x_desc"],
            {(root_x, root_x, 0), (root_x, child_b, 1), (root_x, grandchild_c, 2)},
        )

    def test_08_auditlog_time_filters_trace_id_and_password_masking(self):
        # 1) 创建用户并修改密码，验证敏感密码字段脱敏及异步写入 trace_id
        self._create_user(
            username="audit_pwd_user",
            email="audit_pwd@example.com",
            password="MyRawPassword!99",
        )
        pwd_headers = {"token": self._login(self.client, "audit_pwd_user", "MyRawPassword!99")}
        resp_pwd = self.client.post(
            "/api/v1/base/update_password",
            json={"old_password": "MyRawPassword!99", "new_password": "NewRawPassword!88"},
            headers={**pwd_headers, "X-Request-ID": "trace-audit-test-001"},
        )
        self.assertEqual(resp_pwd.status_code, 200, resp_pwd.text)
        self.assertEqual(resp_pwd.headers.get("X-Request-ID"), "trace-audit-test-001")

        # 2) 验证时间与状态码查询参数（无参、空串、整数、naive、UTC/带时区）均返回 200
        time_param_cases = [
            {},
            {"status": ""},
            {"status": "", "start_time": "", "end_time": ""},
            {"status": 200},
            {"start_time": "", "end_time": ""},
            {"start_time": "2020-01-01T00:00:00", "end_time": "2099-12-31T23:59:59"},
            {"start_time": "2020-01-01T00:00:00Z", "end_time": "2099-12-31T23:59:59+08:00"},
        ]
        for params in time_param_cases:
            r = self.client.get(
                "/api/v1/auditlog/list",
                params={"page": 1, "page_size": 20, **params},
                headers=self.admin_headers,
            )
            self.assertEqual(r.status_code, 200, f"params={params}: {r.text}")

        # 3) 等待异步审计任务落库后验证密码脱敏与 trace_id 字段
        self.client.portal.call(flush_pending_audit_logs)

        async def fetch_sensitive_logs() -> tuple[AuditLog | None, AuditLog | None]:
            async with database.AsyncSessionLocal() as session:
                create_log = await session.scalar(
                    select(AuditLog)
                    .where(AuditLog.path == "/api/v1/user/create", AuditLog.status == 200)
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
                pwd_log = await session.scalar(
                    select(AuditLog)
                    .where(AuditLog.path == "/api/v1/base/update_password", AuditLog.status == 200)
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
                return create_log, pwd_log

        create_log, pwd_log = self.client.portal.call(fetch_sensitive_logs)
        self.assertIsNotNone(create_log)
        assert create_log is not None
        self.assertEqual(create_log.request_args["password"], "***")
        self.assertNotIn("MyRawPassword!99", str(create_log.request_args))
        self.assertTrue(bool(create_log.module))
        self.assertTrue(bool(create_log.summary))
        self.assertTrue(bool(create_log.trace_id))

        self.assertIsNotNone(pwd_log)
        assert pwd_log is not None
        self.assertEqual(pwd_log.request_args["old_password"], "***")
        self.assertEqual(pwd_log.request_args["new_password"], "***")
        self.assertEqual(pwd_log.trace_id, "trace-audit-test-001")
        self.assertNotIn("MyRawPassword!99", str(pwd_log.request_args))
        self.assertNotIn("NewRawPassword!88", str(pwd_log.request_args))

    def test_09_menu_control_status_toggle_and_filtering(self):
        """验证 Menu.status 停用后在 /base/userperms 过滤但仍保留在管理树中，重新激活后恢复。"""
        tree = self._get_menu_tree(include_controls=True)
        role_page = _find_node_by_name(tree, "角色管理")
        user_page = _find_node_by_name(tree, "用户管理")
        sys_catalog = _find_node_by_name(tree, "系统管理")
        target_btn = next(
            ctrl
            for ctrl in user_page["children"]
            if ctrl["menu_type"] == "button" and ctrl["perms"] == "system:user:create"
        )
        target_tab = next(
            ctrl
            for ctrl in role_page["children"]
            if ctrl["menu_type"] == "tab" and ctrl["perms"] == "system:role:tab:api"
        )

        role_id = self._create_role("active_toggle_role", "测试激活开关")
        auth_resp = self.client.post(
            "/api/v1/role/authorized",
            json={
                "id": role_id,
                "menu_ids": [sys_catalog["id"], user_page["id"], role_page["id"], target_btn["id"], target_tab["id"]],
                "api_infos": [],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(auth_resp.status_code, 200, auth_resp.text)
        self._create_user(
            username="active_toggle_user",
            email="active_toggle@example.com",
            role_ids=[role_id],
        )
        user_headers = {"token": self._login(self.client, "active_toggle_user", "User123!@#")}

        # 初始状态（status=0）：超管与该用户均拥有这两个 perms
        self.assertEqual(target_btn["status"], CommonStatus.NORMAL.value)
        self.assertEqual(target_tab["status"], CommonStatus.NORMAL.value)
        admin_perms_before = self.client.get("/api/v1/base/userperms", headers=self.admin_headers).json()["data"]
        user_perms_before = self.client.get("/api/v1/base/userperms", headers=user_headers).json()["data"]
        self.assertIn("system:user:create", admin_perms_before)
        self.assertIn("system:role:tab:api", admin_perms_before)
        self.assertEqual(user_perms_before, ["system:role:tab:api", "system:user:create"])

        # 停用这两个控件（局部更新仅传 id 与 status）
        try:
            for ctrl_id in (target_btn["id"], target_tab["id"]):
                resp_off = self._update_menu({"id": ctrl_id, "status": CommonStatus.DISABLED.value})
                self.assertEqual(resp_off.status_code, 200, resp_off.text)

            controls_resp = self.client.get(
                "/api/v1/menu/controls",
                params={"menu_id": role_page["id"]},
                headers=self.admin_headers,
            )
            self.assertEqual(controls_resp.status_code, 200, controls_resp.text)
            tab_item = next(t for t in controls_resp.json()["data"]["tabs"] if t["id"] == target_tab["id"])
            self.assertEqual(tab_item["status"], CommonStatus.DISABLED.value)

            admin_perms_off = self.client.get("/api/v1/base/userperms", headers=self.admin_headers).json()["data"]
            user_perms_off = self.client.get("/api/v1/base/userperms", headers=user_headers).json()["data"]
            self.assertNotIn("system:user:create", admin_perms_off)
            self.assertNotIn("system:role:tab:api", admin_perms_off)
            self.assertEqual(user_perms_off, [])
        finally:
            for ctrl_id in (target_btn["id"], target_tab["id"]):
                resp_on = self._update_menu({"id": ctrl_id, "status": CommonStatus.NORMAL.value})
                self.assertEqual(resp_on.status_code, 200, resp_on.text)

        user_perms_restored = self.client.get("/api/v1/base/userperms", headers=user_headers).json()["data"]
        self.assertEqual(user_perms_restored, ["system:role:tab:api", "system:user:create"])

    def test_10_dept_parent_change_superuser_only(self):
        """验证仅超级管理员可修改部门父级，非超级管理员修改 parent_id 返回 403。"""
        dept_parent = self._create_dept("权限测试父部")
        dept_target = self._create_dept("权限测试待迁部")

        role_id = self._create_role("dept_editor_role", "仅可编辑部门基本字段")
        auth_resp = self.client.post(
            "/api/v1/role/authorized",
            json={
                "id": role_id,
                "menu_ids": [],
                "api_infos": [{"path": "/api/v1/dept/update", "method": "POST"}],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(auth_resp.status_code, 200, auth_resp.text)

        self._create_user(
            username="dept_normal_editor",
            email="dept_normal_editor@example.com",
            role_ids=[role_id],
        )
        normal_headers = {"token": self._login(self.client, "dept_normal_editor", "User123!@#")}

        r_forbidden_up = self.client.post(
            "/api/v1/dept/update",
            json={"id": dept_target, "name": "权限测试待迁部", "parent_id": dept_parent, "sort": 0, "desc": ""},
            headers=normal_headers,
        )
        self.assertEqual(r_forbidden_up.status_code, 403, r_forbidden_up.text)
        self.assertIn("仅超级管理员允许修改父级部门", r_forbidden_up.text)

        r_normal_fields = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "sort": 2,
                "desc": "普通用户修改备注",
            },
            headers=normal_headers,
        )
        self.assertEqual(r_normal_fields.status_code, 200, r_normal_fields.text)

        r_admin_move = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": dept_parent,
                "sort": 2,
                "desc": "普通用户修改备注",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(r_admin_move.status_code, 200, r_admin_move.text)

        async def fetch_dept_and_closures() -> tuple[int, set[tuple[int, int, int]]]:
            async with database.AsyncSessionLocal() as session:
                dept_obj = await session.scalar(select(Dept).where(Dept.id == dept_target))
                assert dept_obj is not None
                closures = (
                    await session.scalars(select(DeptClosure).where(DeptClosure.descendant == dept_target))
                ).all()
                return dept_obj.parent_id, {(c.ancestor, c.descendant, c.level) for c in closures}

        parent_after_move, closures_after_move = self.client.portal.call(fetch_dept_and_closures)
        self.assertEqual(parent_after_move, dept_parent)
        self.assertEqual(
            closures_after_move,
            {(dept_parent, dept_target, 1), (dept_target, dept_target, 0)},
        )

        r_forbidden_reset = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "sort": 2,
                "desc": "普通用户修改备注",
            },
            headers=normal_headers,
        )
        self.assertEqual(r_forbidden_reset.status_code, 403, r_forbidden_reset.text)

        r_admin_reset = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "sort": 2,
                "desc": "普通用户修改备注",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(r_admin_reset.status_code, 200, r_admin_reset.text)

        parent_after_reset, closures_after_reset = self.client.portal.call(fetch_dept_and_closures)
        self.assertEqual(parent_after_reset, 0)
        self.assertEqual(closures_after_reset, {(dept_target, dept_target, 0)})

    def test_11_self_builtin_superuser_protection_and_reset_password(self):
        """验证自身保护、最后一个启用超管保护、内置角色/菜单保护及随机强密码重置。"""

        async def fetch_admin_id() -> int:
            async with database.AsyncSessionLocal() as session:
                uid = await session.scalar(select(User.id).where(User.username == "admin"))
                assert uid is not None
                return int(uid)

        admin_id = self.client.portal.call(fetch_admin_id)

        # 1) 禁止删除或停用自己
        r_del_self = self.client.delete(
            "/api/v1/user/delete",
            params={"user_id": admin_id},
            headers=self.admin_headers,
        )
        self.assertEqual(r_del_self.status_code, 400, r_del_self.text)

        r_disable_self = self.client.post(
            "/api/v1/user/update",
            json={"id": admin_id, "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(r_disable_self.status_code, 400, r_disable_self.text)

        # 2) 创建另一个超管，禁止从外部删除/停用最后一个启用超管
        second_super_id = self._create_user(
            username="second_super",
            email="second_super@example.com",
            password="SuperUser!123",
            is_superuser=True,
        )
        second_headers = {"token": self._login(self.client, "second_super", "SuperUser!123")}
        # 先删除 admin -> 成功（因为还有 second_super）? 不破坏后续状态，我们反过来测试：
        # 先用 admin 停用 second_super -> 成功；此时 admin 是唯一启用超管，用 admin 无法降级自己
        r_disable_second = self.client.post(
            "/api/v1/user/update",
            json={"id": second_super_id, "status": CommonStatus.DISABLED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(r_disable_second.status_code, 200, r_disable_second.text)
        # second_super 已停用，其旧 token 被拒绝
        self.assertEqual(
            self.client.get("/api/v1/base/userinfo", headers=second_headers).status_code,
            401,
        )
        # admin 作为最后一个启用超管，不能被降级为普通用户
        r_demote_last = self.client.post(
            "/api/v1/user/update",
            json={"id": admin_id, "is_superuser": False},
            headers=self.admin_headers,
        )
        self.assertEqual(r_demote_last.status_code, 400, r_demote_last.text)

        # 3) 内置角色与内置菜单禁止删除，内置角色禁止修改编码
        role_list = self.client.get("/api/v1/role/list", headers=self.admin_headers).json()["data"]
        builtin_role = next(r for r in role_list if r["is_builtin"])
        r_del_builtin_role = self.client.delete(
            "/api/v1/role/delete",
            params={"role_id": builtin_role["id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(r_del_builtin_role.status_code, 400, r_del_builtin_role.text)

        r_chg_builtin_code = self.client.post(
            "/api/v1/role/update",
            json={"id": builtin_role["id"], "code": "hacked_code"},
            headers=self.admin_headers,
        )
        self.assertEqual(r_chg_builtin_code.status_code, 400, r_chg_builtin_code.text)

        tree = self._get_menu_tree()
        user_page = _find_node_by_name(tree, "用户管理")
        r_del_builtin_menu = self._delete_menu(user_page["id"])
        self.assertEqual(r_del_builtin_menu.status_code, 400, r_del_builtin_menu.text)

        # 4) reset_password 自动生成 12 位强密码 + 设置 must_change_password=True + 吊销旧 Token
        target_uid = self._create_user(
            username="reset_pwd_target",
            email="reset_pwd_target@example.com",
            password="InitialPwd!123",
        )
        old_headers = {"token": self._login(self.client, "reset_pwd_target", "InitialPwd!123")}

        r_reset_auto = self.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": target_uid},
            headers=self.admin_headers,
        )
        self.assertEqual(r_reset_auto.status_code, 200, r_reset_auto.text)
        generated_pwd = r_reset_auto.json()["data"]["new_password"]
        self.assertEqual(len(generated_pwd), 12)
        self.assertNotEqual(generated_pwd, "123456")

        # 旧密码与旧 token 失效
        self.assertEqual(
            self.client.get("/api/v1/base/userinfo", headers=old_headers).status_code,
            401,
        )
        # 新密码可正常登录且 must_change_password=True
        new_token = self._login(self.client, "reset_pwd_target", generated_pwd)
        me_resp = self.client.get("/api/v1/base/userinfo", headers={"token": new_token})
        self.assertEqual(me_resp.status_code, 200)
        self.assertTrue(me_resp.json()["data"]["must_change_password"])

        # 指定新密码重置
        r_reset_manual = self.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": target_uid, "new_password": "ManualNew!789"},
            headers=self.admin_headers,
        )
        self.assertEqual(r_reset_manual.status_code, 200, r_reset_manual.text)
        self.assertEqual(r_reset_manual.json()["data"]["new_password"], "ManualNew!789")
        self._login(self.client, "reset_pwd_target", "ManualNew!789")

    def test_12_cache_menu_api_public_api_and_error_log(self):
        """验证轻量命名空间缓存失效、is_public/menu_api 鉴权以及未捕获异常写入 ErrorLog。"""
        # 1) LocalCache 命名空间版本号失效
        c = LocalCache()
        v1 = c.get_version("dict")
        c.set("dict", "k1", "v1")
        self.assertEqual(c.get("dict", "k1"), "v1")
        v2 = c.invalidate("dict")
        self.assertEqual(v2, v1 + 1)
        self.assertIsNone(c.get("dict", "k1"))

        # 2) menu_api 与 is_public 鉴权验证
        role_id = self._create_role("menu_api_role", "测试按钮绑定API与公开API")
        self._create_user(
            username="menu_api_user",
            email="menu_api_user@example.com",
            role_ids=[role_id],
        )
        user_headers = {"token": self._login(self.client, "menu_api_user", "User123!@#")}

        # 初始无 /api/v1/role/list 权限 -> 403
        self.assertEqual(self.client.get("/api/v1/role/list", headers=user_headers).status_code, 403)

        async def bind_menu_api_and_public() -> tuple[int, int]:
            async with database.AsyncSessionLocal() as session:
                role_list_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/role/list")
                )
                dept_list_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/dept/list")
                )
                role_btn = await session.scalar(select(Menu).where(Menu.perms == "system:role:create"))
                role_page = await session.scalar(select(Menu).where(Menu.path == "role"))
                sys_cat = await session.scalar(select(Menu).where(Menu.path == "/system"))
                role_obj = await session.scalar(
                    select(Role).options(selectinload(Role.menus)).where(Role.id == role_id)
                )
                assert all([role_list_api, dept_list_api, role_btn, role_page, sys_cat, role_obj])

                dept_list_api.is_public = True
                role_btn_loaded = await session.scalar(
                    select(Menu).options(selectinload(Menu.apis)).where(Menu.id == role_btn.id)
                )
                assert role_btn_loaded is not None
                role_btn_loaded.apis = [role_list_api]
                role_obj.menus = [sys_cat, role_page, role_btn_loaded]
                await session.commit()
                return dept_list_api.id, role_btn_loaded.id

        dept_api_id, role_btn_id = self.client.portal.call(bind_menu_api_and_public)
        invalidate_permission_cache()
        try:
            # 绑定 menu_api 后允许访问 /api/v1/role/list，且 is_public=True 允许访问 /api/v1/dept/list
            self.assertEqual(self.client.get("/api/v1/role/list", headers=user_headers).status_code, 200)
            self.assertEqual(self.client.get("/api/v1/dept/list", headers=user_headers).status_code, 200)
        finally:

            async def cleanup_api_flags() -> None:
                async with database.AsyncSessionLocal() as session:
                    dept_api = await session.scalar(select(Api).where(Api.id == dept_api_id))
                    if dept_api is not None:
                        dept_api.is_public = False
                    btn = await session.scalar(
                        select(Menu).options(selectinload(Menu.apis)).where(Menu.id == role_btn_id)
                    )
                    if btn is not None:
                        btn.apis = []
                    await session.commit()

            self.client.portal.call(cleanup_api_flags)
            invalidate_permission_cache()

        # 3) 未捕获异常写入 ErrorLog 并返回 500 + trace_id
        from starlette.requests import Request

        from app.core.exceptions import UnhandledExceptionHandle

        async def trigger_error_handle() -> str:
            scope = {
                "type": "http",
                "method": "GET",
                "path": "/api/v1/test-boom",
                "query_string": b"foo=bar",
                "headers": [],
                "state": {"trace_id": "trace-boom-001", "client_ip": "127.0.0.1", "user_agent": "pytest"},
            }
            req = Request(scope)
            try:
                raise RuntimeError("boom-for-test")
            except RuntimeError as exc:
                resp = await UnhandledExceptionHandle(req, exc)
                self.assertEqual(resp.status_code, 500)
                self.assertEqual(resp.headers.get("X-Request-ID"), "trace-boom-001")
                await flush_pending_error_logs()
                return "trace-boom-001"

        trace_id = self.client.portal.call(trigger_error_handle)

        async def fetch_error_log() -> ErrorLog | None:
            async with database.AsyncSessionLocal() as session:
                return await session.scalar(select(ErrorLog).where(ErrorLog.trace_id == trace_id))

        err_row = self.client.portal.call(fetch_error_log)
        self.assertIsNotNone(err_row)
        assert err_row is not None
        self.assertEqual(err_row.exception_name, "RuntimeError")
        self.assertIn("boom-for-test", err_row.exception_message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
