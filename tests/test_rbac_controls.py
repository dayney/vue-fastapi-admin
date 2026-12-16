import unittest
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import app
from app.core import database
from app.models.admin import AuditLog, Dept, DeptClosure, Role
from tests.conftest import reset_test_database, seed_test_database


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
    """覆盖菜单按钮/页签控件、RBAC 原子授权、正交鉴权隔离及存量修复回归测试。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login(cls.client, "admin", "123456")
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

    def _create_role(self, name: str, desc: str = "") -> int:
        resp = self.client.post(
            "/api/v1/role/create",
            json={"name": name, "desc": desc},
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
        dept_id: int = 0,
    ) -> int:
        resp = self.client.post(
            "/api/v1/user/create",
            json={
                "username": username,
                "email": email,
                "password": password,
                "is_active": True,
                "is_superuser": False,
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

    def _create_dept(self, name: str, parent_id: int = 0, order: int = 0, desc: str = "") -> int:
        resp = self.client.post(
            "/api/v1/dept/create",
            json={"name": name, "parent_id": parent_id, "order": order, "desc": desc},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def fetch_dept_id() -> int:
            async with database.AsyncSessionLocal() as session:
                dept_id = await session.scalar(select(Dept.id).where(Dept.name == name))
                assert dept_id is not None
                return int(dept_id)

        return self.client.portal.call(fetch_dept_id)

    def test_01_menu_list_controls_visibility_and_counts(self):
        # 默认 include_controls=false 仅返回 catalog 与 menu，并携带准确控件计数
        default_tree = self._get_menu_tree()
        default_nodes = _flatten_nodes(default_tree)
        self.assertTrue(all(node["menu_type"] in ("catalog", "menu") for node in default_nodes))

        expected_counts = {
            "用户管理": (4, 0),
            "角色管理": (4, 2),
            "菜单管理": (3, 0),
            "API管理": (4, 0),
            "部门管理": (3, 0),
            "审计日志": (0, 0),
            "一级菜单": (0, 0),
        }
        for page_name, (exp_btn, exp_tab) in expected_counts.items():
            node = _find_node_by_name(default_tree, page_name)
            self.assertEqual(node["button_count"], exp_btn, page_name)
            self.assertEqual(node["tab_count"], exp_tab, page_name)

        # include_controls=true 返回包含 button/tab 的完整树
        full_tree = self._get_menu_tree(include_controls=True)
        full_nodes = _flatten_nodes(full_tree)
        buttons = [n for n in full_nodes if n["menu_type"] == "button"]
        tabs = [n for n in full_nodes if n["menu_type"] == "tab"]
        self.assertEqual(len(buttons), 18)
        self.assertEqual(len(tabs), 2)

        role_page = _find_node_by_name(full_tree, "角色管理")
        self.assertEqual(len([c for c in role_page["children"] if c["menu_type"] == "button"]), 4)
        self.assertEqual(len([c for c in role_page["children"] if c["menu_type"] == "tab"]), 2)

    def test_02_menu_controls_and_get(self):
        full_tree = self._get_menu_tree(include_controls=True)
        catalog_node = _find_node_by_name(full_tree, "系统管理")
        role_page = _find_node_by_name(full_tree, "角色管理")
        button_node = next(c for c in role_page["children"] if c["menu_type"] == "button")
        tab_node = next(c for c in role_page["children"] if c["menu_type"] == "tab")

        # 合法页面返回 page、buttons、tabs，且严格按 (order, id) 升序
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
        btn_keys = [(item["order"], item["id"]) for item in controls_data["buttons"]]
        tab_keys = [(item["order"], item["id"]) for item in controls_data["tabs"]]
        self.assertEqual(btn_keys, sorted(btn_keys))
        self.assertEqual(tab_keys, sorted(tab_keys))
        self.assertEqual(
            [item["perms"] for item in controls_data["tabs"]],
            ["system:role:tab:menu", "system:role:tab:api"],
        )

        # 验证同 order 下按 id 升序排列（创建同 order 两个按钮，随后清理）
        self.assertEqual(
            self._create_menu(
                {
                    "menu_type": "button",
                    "name": "同序按钮A",
                    "perms": "test:sort:btn_a",
                    "parent_id": role_page["id"],
                    "order": 99,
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
                    "order": 99,
                }
            ).status_code,
            200,
        )
        sorted_btns = self.client.get(
            "/api/v1/menu/controls",
            params={"menu_id": role_page["id"]},
            headers=self.admin_headers,
        ).json()["data"]["buttons"]
        sort_pair = [b for b in sorted_btns if b["order"] == 99]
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
                "order": 99,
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
                "order": 1,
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
                    "order": 1,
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
                    "order": 2,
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
                            "order": 1,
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
                        "order": 1,
                    }
                )
                self.assertIn(r_root_create.status_code, (400, 422), r_root_create.text)

            self.assertEqual(self._update_menu({"id": btn_id, "parent_id": 0}).status_code, 400)
            self.assertEqual(self._update_menu({"id": tab_id, "parent_id": 0}).status_code, 400)

            # 2) perms 缺失、格式非法、重复拦截
            for ctrl_type in ("button", "tab"):
                # 缺失 perms：create 触发 422，update 清空触发 400
                r_missing = self._create_menu(
                    {
                        "menu_type": ctrl_type,
                        "name": "缺少perms",
                        "parent_id": page_node["id"],
                        "order": 9,
                    }
                )
                self.assertIn(r_missing.status_code, (400, 422), r_missing.text)

                # 非法 perms 格式
                for bad_perm in ("invalid", "Test:bad:perm", "1bad:perm", "sys:user:A"):
                    r_bad_fmt = self._create_menu(
                        {
                            "menu_type": ctrl_type,
                            "name": "格式非法",
                            "perms": bad_perm,
                            "parent_id": page_node["id"],
                            "order": 9,
                        }
                    )
                    self.assertIn(r_bad_fmt.status_code, (400, 422), f"perm={bad_perm}: {r_bad_fmt.text}")

                # 与已有 perms 重复 → 400
                r_dup = self._create_menu(
                    {
                        "menu_type": ctrl_type,
                        "name": "重复perms",
                        "perms": "system:user:create",
                        "parent_id": page_node["id"],
                        "order": 9,
                    }
                )
                self.assertEqual(r_dup.status_code, 400, r_dup.text)

            # update 置空或改为重复 perms → 400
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

            # 确认页面依然存在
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

        # 1) 传入不存在的 menu_id（同时企图清空 api_infos）→ 400 且原权限不变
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

        # 4) 传入不存在的 api_infos（同时企图清空 menu_ids）→ 400 且原权限不变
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
        # 1) 超管下发检查：usermenu 无 button/tab 且同级按 order 升序；userperms 返回全部 20 个 perms
        admin_menu_resp = self.client.get("/api/v1/base/usermenu", headers=self.admin_headers)
        self.assertEqual(admin_menu_resp.status_code, 200, admin_menu_resp.text)
        admin_tree = admin_menu_resp.json()["data"]
        self._assert_tree_only_menus_and_ordered(admin_tree)

        admin_perms_resp = self.client.get("/api/v1/base/userperms", headers=self.admin_headers)
        self.assertEqual(admin_perms_resp.status_code, 200, admin_perms_resp.text)
        admin_perms = admin_perms_resp.json()["data"]
        self.assertEqual(len(admin_perms), 20)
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
                # 刻意仅授予 /base/userinfo 等无关接口，不授予 /user/create、/role/create、/user/list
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

        # userperms 精确返回授予的 3 个控件 perms
        ortho_perms = self.client.get("/api/v1/base/userperms", headers=ortho_headers).json()["data"]
        self.assertEqual(
            ortho_perms,
            sorted(["system:user:create", "system:role:create", "system:role:tab:menu"]),
        )
        self._assert_tree_only_menus_and_ordered(
            self.client.get("/api/v1/base/usermenu", headers=ortho_headers).json()["data"]
        )

        # 拥有前端 button perms，但无 role_api 授权 → 后端业务接口返回 403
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
        orders = [node["order"] for node in nodes]
        self.assertEqual(orders, sorted(orders), f"同级菜单未按 order 排序: {orders}")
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
        self._create_user(
            username="reg_user_stale_dept",
            email="reg_stale@example.com",
            role_ids=[any_role_id],
            dept_id=888888,
        )

        resp = self.client.get(
            "/api/v1/user/list",
            params={"page": 1, "page_size": 100},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        by_name = {item["username"]: item for item in resp.json()["data"]}

        for uname in ("reg_user_valid_dept", "reg_user_zero_dept", "reg_user_stale_dept"):
            self.assertIn(uname, by_name)
            self.assertNotIn("password", by_name[uname])
            self.assertIsInstance(by_name[uname]["roles"], list)
            self.assertEqual(len(by_name[uname]["roles"]), 1)

        self.assertEqual(by_name["reg_user_valid_dept"]["dept"]["id"], valid_dept_id)
        self.assertEqual(by_name["reg_user_valid_dept"]["dept"]["name"], "回归正常部门")
        self.assertEqual(by_name["reg_user_zero_dept"]["dept"], {})
        self.assertEqual(by_name["reg_user_stale_dept"]["dept"], {})

    def test_07_dept_update_closure_and_cycle_guard(self):
        root_a = self._create_dept("部门树根A")
        child_b = self._create_dept("部门子B", parent_id=root_a)
        grandchild_c = self._create_dept("部门孙C", parent_id=child_b)
        root_x = self._create_dept("部门树根X")

        # 不可设自身或子孙或不存在节点为父部门
        for bad_parent in (child_b, grandchild_c, 999999):
            r_bad = self.client.post(
                "/api/v1/dept/update",
                json={"id": child_b, "name": "部门子B", "parent_id": bad_parent, "order": 0, "desc": ""},
                headers=self.admin_headers,
            )
            self.assertEqual(r_bad.status_code, 400, f"bad_parent={bad_parent}: {r_bad.text}")

        # 将 child_b 迁移至 root_x 下，验证整棵子树闭包重建正确
        r_move = self.client.post(
            "/api/v1/dept/update",
            json={"id": child_b, "name": "部门子B-迁移", "parent_id": root_x, "order": 1, "desc": "moved"},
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

    def test_08_auditlog_time_filters_and_password_masking(self):
        # 1) 创建用户并修改密码，验证敏感密码字段写入审计日志前已脱敏
        self._create_user(
            username="audit_pwd_user",
            email="audit_pwd@example.com",
            password="MyRawPassword!99",
        )
        pwd_headers = {"token": self._login(self.client, "audit_pwd_user", "MyRawPassword!99")}
        resp_pwd = self.client.post(
            "/api/v1/base/update_password",
            json={"old_password": "MyRawPassword!99", "new_password": "NewRawPassword!88"},
            headers=pwd_headers,
        )
        self.assertEqual(resp_pwd.status_code, 200, resp_pwd.text)

        # 2) 验证时间参数（无参、空串、naive、UTC/带时区）均返回 200
        time_param_cases = [
            {},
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

        # 3) 验证审计日志记录中 password / old_password / new_password 均脱敏为 "***"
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

        self.assertIsNotNone(pwd_log)
        assert pwd_log is not None
        self.assertEqual(pwd_log.request_args["old_password"], "***")
        self.assertEqual(pwd_log.request_args["new_password"], "***")
        self.assertNotIn("MyRawPassword!99", str(pwd_log.request_args))
        self.assertNotIn("NewRawPassword!88", str(pwd_log.request_args))

    def test_09_menu_control_is_active_toggle_and_filtering(self):
        """验证 Menu.is_active 停用后在 /base/userperms 过滤但仍保留在管理树中，重新激活后恢复。"""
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

        # 创建一个拥有这些控件的普通角色与用户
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

        # 初始状态（is_active=True）：超管与该用户均拥有这两个 perms
        self.assertTrue(target_btn["is_active"])
        self.assertTrue(target_tab["is_active"])
        admin_perms_before = self.client.get("/api/v1/base/userperms", headers=self.admin_headers).json()["data"]
        user_perms_before = self.client.get("/api/v1/base/userperms", headers=user_headers).json()["data"]
        self.assertIn("system:user:create", admin_perms_before)
        self.assertIn("system:role:tab:api", admin_perms_before)
        self.assertEqual(user_perms_before, ["system:role:tab:api", "system:user:create"])

        # 停用这两个控件（局部更新仅传 id 与 is_active）
        try:
            for ctrl_id in (target_btn["id"], target_tab["id"]):
                resp_off = self._update_menu({"id": ctrl_id, "is_active": False})
                self.assertEqual(resp_off.status_code, 200, resp_off.text)

            # /menu/controls 与 /menu/list?include_controls=true 仍可看到并反映 is_active=False
            controls_resp = self.client.get(
                "/api/v1/menu/controls",
                params={"menu_id": role_page["id"]},
                headers=self.admin_headers,
            )
            self.assertEqual(controls_resp.status_code, 200, controls_resp.text)
            tab_item = next(t for t in controls_resp.json()["data"]["tabs"] if t["id"] == target_tab["id"])
            self.assertFalse(tab_item["is_active"])

            # /base/userperms 对超管与普通用户均过滤掉已停用控件
            admin_perms_off = self.client.get("/api/v1/base/userperms", headers=self.admin_headers).json()["data"]
            user_perms_off = self.client.get("/api/v1/base/userperms", headers=user_headers).json()["data"]
            self.assertNotIn("system:user:create", admin_perms_off)
            self.assertNotIn("system:role:tab:api", admin_perms_off)
            self.assertEqual(user_perms_off, [])
        finally:
            # 恢复激活状态，确保测试后状态干净
            for ctrl_id in (target_btn["id"], target_tab["id"]):
                resp_on = self._update_menu({"id": ctrl_id, "is_active": True})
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

        # 非超级管理员试图将顶级部门迁移至其他父部门 -> 403
        r_forbidden_up = self.client.post(
            "/api/v1/dept/update",
            json={"id": dept_target, "name": "权限测试待迁部", "parent_id": dept_parent, "order": 0, "desc": ""},
            headers=normal_headers,
        )
        self.assertEqual(r_forbidden_up.status_code, 403, r_forbidden_up.text)
        self.assertIn("仅超级管理员允许修改父级部门", r_forbidden_up.text)

        # 非超级管理员保持 parent_id=0 不变，仅修改 desc/order -> 200
        r_normal_fields = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "order": 2,
                "desc": "普通用户修改备注",
            },
            headers=normal_headers,
        )
        self.assertEqual(r_normal_fields.status_code, 200, r_normal_fields.text)

        # 超级管理员将顶级部门移入 dept_parent -> 200 且闭包重建正确
        r_admin_move = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": dept_parent,
                "order": 2,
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

        # 非超级管理员试图将子部门改回顶级部门 -> 403
        r_forbidden_reset = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "order": 2,
                "desc": "普通用户修改备注",
            },
            headers=normal_headers,
        )
        self.assertEqual(r_forbidden_reset.status_code, 403, r_forbidden_reset.text)

        # 超级管理员将子部门改回顶级部门 -> 200
        r_admin_reset = self.client.post(
            "/api/v1/dept/update",
            json={
                "id": dept_target,
                "name": "权限测试待迁部",
                "parent_id": 0,
                "order": 2,
                "desc": "普通用户修改备注",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(r_admin_reset.status_code, 200, r_admin_reset.text)

        parent_after_reset, closures_after_reset = self.client.portal.call(fetch_dept_and_closures)
        self.assertEqual(parent_after_reset, 0)
        self.assertEqual(closures_after_reset, {(dept_target, dept_target, 0)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
