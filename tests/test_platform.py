import hashlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import lifespan
from app.api.v1.configs import configs_router
from app.api.v1.dicts import dicts_router
from app.api.v1.files import files_router
from app.api.v1.site import site_router
from app.controllers.config import get_config_value
from app.controllers.dict import get_dict_label
from app.core import database
from app.core.cache import local_cache
from app.core.exceptions import NotFoundError
from app.core.init_app import make_middlewares, register_exceptions, register_routers
from app.core.storage import LocalStorage, local_storage
from app.models.admin import User
from app.models.config import SysConfig
from app.models.dict import DictData, DictType
from app.models.enums import (
    BackupStatus,
    CommonStatus,
    ConfigValueType,
    DataScope,
    JobStatus,
    LoginResult,
    LoginType,
    MenuType,
    NoticeType,
    OperateType,
    UserSex,
)
from app.models.file import FileRecord
from app.settings.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database

# 最小合法各格式文件魔数载荷
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 16
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
ZIP_BYTES = b"PK\x03\x04" + b"\x14\x00\x00\x00\x08\x00" + b"\x00" * 20
SVG_SAFE_BYTES = b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><circle cx="8" cy="8" r="6"/></svg>'


def _build_platform_test_app() -> FastAPI:
    """构建测试用 FastAPI 应用并挂载平台模块四个子路由（不修改仓库 v1 入口）。"""
    test_app = FastAPI(
        title="PlatformTestApp",
        middleware=make_middlewares(),
        lifespan=lifespan,
    )
    register_exceptions(test_app)
    register_routers(test_app, prefix="/api")
    test_app.include_router(dicts_router, prefix="/api/v1/dict")
    test_app.include_router(configs_router, prefix="/api/v1/config")
    test_app.include_router(site_router, prefix="/api/v1/site")
    test_app.include_router(files_router, prefix="/api/v1/file")
    return test_app


class TestPlatformModules(unittest.TestCase):
    """覆盖数据字典、参数配置、站点配置与本地文件存储全链路测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        reset_test_database()
        seed_test_database()
        local_cache.clear()
        cls._orig_storage_dir = settings.STORAGE_DIR
        cls._temp_dir = tempfile.TemporaryDirectory(prefix="vfa_test_uploads_")
        settings.STORAGE_DIR = cls._temp_dir.name

        cls._app = _build_platform_test_app()
        cls._client_cm = TestClient(cls._app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login(cls.client, "admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}

        # 创建无额外权限的普通用户用于鉴权与 RBAC 隔离验证
        cls.plain_user_id = cls._create_plain_user(
            cls.client,
            cls.admin_headers,
            username="platform_plain_user",
            email="platform_plain@example.com",
        )
        cls.plain_token = cls._login(cls.client, "platform_plain_user", "User123!@#")
        cls.plain_headers = {"token": cls.plain_token}

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        settings.STORAGE_DIR = cls._orig_storage_dir
        cls._temp_dir.cleanup()
        local_cache.clear()

    @staticmethod
    def _login(client: TestClient, username: str, password: str) -> str:
        resp = client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    @staticmethod
    def _create_plain_user(
        client: TestClient,
        admin_headers: dict[str, str],
        *,
        username: str,
        email: str,
    ) -> int:
        role_resp = client.post(
            "/api/v1/role/create",
            json={"name": "平台测试受限角色", "code": "platform_limited", "desc": ""},
            headers=admin_headers,
        )
        assert role_resp.status_code == 200, role_resp.text
        roles = client.get(
            "/api/v1/role/list",
            params={"page": 1, "page_size": 20, "role_name": "平台测试受限角色"},
            headers=admin_headers,
        ).json()["data"]
        role_id = next(r["id"] for r in roles if r["code"] == "platform_limited")

        user_resp = client.post(
            "/api/v1/user/create",
            json={
                "username": username,
                "email": email,
                "password": "User123!@#",
                "status": CommonStatus.NORMAL.value,
                "is_superuser": False,
                "role_ids": [role_id],
            },
            headers=admin_headers,
        )
        assert user_resp.status_code == 200, user_resp.text
        users = client.get(
            "/api/v1/user/list",
            params={"page": 1, "page_size": 20, "username": username},
            headers=admin_headers,
        ).json()["data"]
        return int(next(u["id"] for u in users if u["username"] == username))

    def test_01_dict_crud_cascade_cache_export_and_builtin_guard(self) -> None:
        # 1) 列表与权限隔离：受限用户不可访问管理列表，但可调用 /dict/data/all
        self.assertEqual(self.client.get("/api/v1/dict/type/list", headers=self.plain_headers).status_code, 403)
        all_plain = self.client.get("/api/v1/dict/data/all", headers=self.plain_headers)
        self.assertEqual(all_plain.status_code, 200, all_plain.text)
        self.assertIn("common_status", all_plain.json()["data"])

        # 2) 查询内置字典并校验内置保护（不可改 type 不可删）
        list_resp = self.client.get(
            "/api/v1/dict/type/list",
            params={"page": 1, "page_size": 20, "keyword": "common_status"},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        builtin_type = next(item for item in list_resp.json()["data"] if item["type"] == "common_status")
        self.assertTrue(builtin_type["is_builtin"])

        r_builtin_rename = self.client.post(
            "/api/v1/dict/type/update",
            json={"id": builtin_type["id"], "type": "common_status_hacked"},
            headers=self.admin_headers,
        )
        self.assertEqual(r_builtin_rename.status_code, 400, r_builtin_rename.text)

        r_builtin_del = self.client.delete(
            "/api/v1/dict/type/delete",
            params={"id": builtin_type["id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(r_builtin_del.status_code, 400, r_builtin_del.text)

        # 3) 创建自定义字典类型与字典项
        create_type_resp = self.client.post(
            "/api/v1/dict/type/create",
            json={"name": "测试优先级", "type": "test_priority", "remark": "测试用"},
            headers=self.admin_headers,
        )
        self.assertEqual(create_type_resp.status_code, 200, create_type_resp.text)
        type_id = create_type_resp.json()["data"]["id"]

        d1 = self.client.post(
            "/api/v1/dict/data/create",
            json={
                "dict_type": "test_priority",
                "label": "高",
                "value": "high",
                "sort": 1,
                "color_type": "danger",
                "label_i18n": {"en-US": "High"},
            },
            headers=self.admin_headers,
        )
        self.assertEqual(d1.status_code, 200, d1.text)
        d1_id = d1.json()["data"]["id"]

        # 存在未删字典项时禁止删除字典类型
        del_with_items = self.client.delete(
            "/api/v1/dict/type/delete",
            params={"id": type_id},
            headers=self.admin_headers,
        )
        self.assertEqual(del_with_items.status_code, 400, del_with_items.text)

        # 4) 验证 /dict/data/all 缓存命中与改 type 编码级联 + 缓存自动失效
        grouped_before = self.client.get("/api/v1/dict/data/all", headers=self.admin_headers).json()["data"]
        self.assertIn("test_priority", grouped_before)
        self.assertEqual(grouped_before["test_priority"][0]["label"], "高")
        version_before = local_cache.get_version("dict")

        # 修改自定义 DictType.type -> 验证数据库 DictData.dict_type 级联更新与缓存失效
        upd_type = self.client.post(
            "/api/v1/dict/type/update",
            json={"id": type_id, "type": "test_priority_v2", "name": "测试优先级V2"},
            headers=self.admin_headers,
        )
        self.assertEqual(upd_type.status_code, 200, upd_type.text)
        self.assertGreater(local_cache.get_version("dict"), version_before)

        grouped_after = self.client.get("/api/v1/dict/data/all", headers=self.admin_headers).json()["data"]
        self.assertNotIn("test_priority", grouped_after)
        self.assertIn("test_priority_v2", grouped_after)
        self.assertEqual(grouped_after["test_priority_v2"][0]["dict_type"], "test_priority_v2")

        async def _check_cascade_and_helper() -> str:
            async with database.AsyncSessionLocal() as session:
                row = await session.scalar(select(DictData).where(DictData.id == d1_id))
                assert row is not None and row.dict_type == "test_priority_v2"
                label = await get_dict_label(session, "test_priority_v2", "high")
                try:
                    await get_dict_label(session, "test_priority_v2", "nonexistent")
                    raise AssertionError("缺失字典键值应抛出 NotFoundError")
                except NotFoundError:
                    pass
                return label

        self.assertEqual(self.client.portal.call(_check_cascade_and_helper), "高")

        # 5) 刷新缓存与 UTF-8 BOM CSV 导出
        refresh_resp = self.client.post("/api/v1/dict/refresh", headers=self.admin_headers)
        self.assertEqual(refresh_resp.status_code, 200, refresh_resp.text)

        export_resp = self.client.get("/api/v1/dict/type/export", headers=self.admin_headers)
        self.assertEqual(export_resp.status_code, 200)
        self.assertTrue(export_resp.content.startswith(b"\xef\xbb\xbf"))
        csv_text = export_resp.content.decode("utf-8-sig")
        self.assertIn("test_priority_v2", csv_text)
        self.assertIn("common_status", csv_text)

        # 6) 软删除字典项后再软删除字典类型
        self.assertEqual(
            self.client.delete(
                "/api/v1/dict/data/delete", params={"id": d1_id}, headers=self.admin_headers
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/dict/type/delete", params={"id": type_id}, headers=self.admin_headers
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/v1/dict/type/get", params={"id": type_id}, headers=self.admin_headers).status_code,
            404,
        )

        # 验证数据库软删除标记
        async def _verify_soft_deleted() -> None:
            async with database.AsyncSessionLocal() as session:
                dt = await session.scalar(select(DictType).where(DictType.id == type_id))
                assert dt is not None and dt.deleted_at is not None

        self.client.portal.call(_verify_soft_deleted)

    def test_02_config_validation_masking_builtin_and_fail_fast(self) -> None:
        # 1) 非法 value_type 格式创建拦截
        for bad_type, bad_val in (
            ("number", "not_a_number"),
            ("number", "NaN"),
            ("boolean", "maybe"),
            ("json", "{invalid_json"),
        ):
            r = self.client.post(
                "/api/v1/config/create",
                json={
                    "category": "custom",
                    "name": "非法格式测试",
                    "config_key": f"test.bad.{bad_type}",
                    "value": bad_val,
                    "value_type": bad_type,
                },
                headers=self.admin_headers,
            )
            self.assertIn(r.status_code, (400, 422), f"{bad_type}={bad_val}: {r.text}")

        # 2) 创建 visible=False 的敏感参数及 boolean/number/json 参数
        secret_resp = self.client.post(
            "/api/v1/config/create",
            json={
                "category": "sys",
                "name": "第三方密钥",
                "config_key": "test.secret_token",
                "value": "super-secret-xyz",
                "value_type": "string",
                "visible": False,
                "is_public": False,
            },
            headers=self.admin_headers,
        )
        self.assertEqual(secret_resp.status_code, 200, secret_resp.text)
        secret_id = secret_resp.json()["data"]["id"]

        bool_resp = self.client.post(
            "/api/v1/config/create",
            json={
                "category": "sys",
                "name": "测试布尔开关",
                "config_key": "test.flag_false",
                "value": "false",
                "value_type": "boolean",
                "visible": True,
            },
            headers=self.admin_headers,
        )
        self.assertEqual(bool_resp.status_code, 200, bool_resp.text)
        bool_id = bool_resp.json()["data"]["id"]

        # 列表返回值中 visible=False 参数必须脱敏为 ******
        list_resp = self.client.get(
            "/api/v1/config/list",
            params={"page": 1, "page_size": 20, "config_key": "test."},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        by_key = {item["config_key"]: item for item in list_resp.json()["data"]}
        self.assertEqual(by_key["test.secret_token"]["value"], "******")
        self.assertEqual(by_key["test.flag_false"]["value"], "false")

        # 更新非法值拦截
        bad_upd = self.client.post(
            "/api/v1/config/update",
            json={"id": bool_id, "value": "invalid_bool"},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_upd.status_code, 400, bad_upd.text)

        # 3) 内置参数保护（不可改 config_key、不可删除）
        builtin_list = self.client.get(
            "/api/v1/config/list",
            params={"page": 1, "page_size": 10, "config_key": "security.password_min_length"},
            headers=self.admin_headers,
        ).json()["data"]
        builtin_cfg = builtin_list[0]
        self.assertTrue(builtin_cfg["is_builtin"])
        self.assertEqual(
            self.client.post(
                "/api/v1/config/update",
                json={"id": builtin_cfg["id"], "config_key": "security.hacked"},
                headers=self.admin_headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/config/delete",
                params={"id": builtin_cfg["id"]},
                headers=self.admin_headers,
            ).status_code,
            400,
        )

        # 4) get_config_value 类型转换、False/0 缓存命中、缺失抛 NotFoundError
        async def _verify_get_config_value() -> None:
            async with database.AsyncSessionLocal() as session:
                local_cache.invalidate("config")
                flag = await get_config_value(session, "test.flag_false")
                assert flag is False
                # 第二次走缓存命中，False 绝不被当成缓存未命中
                flag_cached = await get_config_value(session, "test.flag_false")
                assert flag_cached is False

                pwd_len = await get_config_value(session, "security.password_min_length")
                assert pwd_len == 8 and isinstance(pwd_len, int)

                exts = await get_config_value(session, "infra.upload_allowed_extensions")
                assert isinstance(exts, list) and "png" in exts

                try:
                    await get_config_value(session, "nonexistent.config.key")
                    raise AssertionError("缺失配置项必须直接抛出 NotFoundError")
                except NotFoundError:
                    pass

        self.client.portal.call(_verify_get_config_value)

        # 更新值自动失效缓存
        self.assertEqual(
            self.client.post(
                "/api/v1/config/update",
                json={"id": bool_id, "value": "true"},
                headers=self.admin_headers,
            ).status_code,
            200,
        )

        async def _verify_updated_value() -> bool:
            async with database.AsyncSessionLocal() as session:
                return await get_config_value(session, "test.flag_false")

        self.assertTrue(self.client.portal.call(_verify_updated_value))

        # 刷新缓存 & 删除自定义参数
        self.assertEqual(self.client.post("/api/v1/config/refresh", headers=self.admin_headers).status_code, 200)
        self.assertEqual(
            self.client.delete(
                "/api/v1/config/delete", params={"id": secret_id}, headers=self.admin_headers
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete("/api/v1/config/delete", params={"id": bool_id}, headers=self.admin_headers).status_code,
            200,
        )

    def test_03_site_public_whitelist_and_batch_update(self) -> None:
        # 1) 新增非 site 且 is_public=True、site 且 is_public=False 的参数，验证白名单严格过滤
        extra_non_site_id = self.client.post(
            "/api/v1/config/create",
            json={
                "category": "custom",
                "name": "非站点公开参数",
                "config_key": "custom.public_leak_test",
                "value": "should_not_appear",
                "value_type": "string",
                "is_public": True,
            },
            headers=self.admin_headers,
        ).json()["data"]["id"]

        extra_private_site_id = self.client.post(
            "/api/v1/config/create",
            json={
                "category": "site",
                "name": "站点内部参数",
                "config_key": "site.internal_secret",
                "value": "internal_only",
                "value_type": "string",
                "is_public": False,
            },
            headers=self.admin_headers,
        ).json()["data"]["id"]

        try:
            # 免鉴权访问 /site/public
            pub_resp = self.client.get("/api/v1/site/public")
            self.assertEqual(pub_resp.status_code, 200, pub_resp.text)
            pub_data = pub_resp.json()["data"]
            self.assertEqual(pub_data["site.name"], "Vue FastAPI Admin")
            self.assertIs(pub_data["site.watermark_enabled"], False)
            self.assertIs(pub_data["site.maintenance_mode"], False)
            self.assertIs(pub_data["security.captcha_enabled"], False)
            # 严禁泄露非公开安全/基础参数与非公开站点参数或非站点参数
            self.assertNotIn("security.password_min_length", pub_data)
            self.assertNotIn("infra.upload_max_size_mb", pub_data)
            self.assertNotIn("custom.public_leak_test", pub_data)
            self.assertNotIn("site.internal_secret", pub_data)

            # 受限用户不可访问 /site/config
            self.assertEqual(self.client.get("/api/v1/site/config", headers=self.plain_headers).status_code, 403)

            # 超管获取全部 category="site" 明细
            cfg_resp = self.client.get("/api/v1/site/config", headers=self.admin_headers)
            self.assertEqual(cfg_resp.status_code, 200, cfg_resp.text)
            site_keys = {item["config_key"] for item in cfg_resp.json()["data"]}
            self.assertIn("site.name", site_keys)
            self.assertIn("site.internal_secret", site_keys)

            # 越权修改非 site 参数应返回 400
            bad_site_save = self.client.post(
                "/api/v1/site/config",
                json={"items": [{"config_key": "security.password_min_length", "value": "6"}]},
                headers=self.admin_headers,
            )
            self.assertEqual(bad_site_save.status_code, 400, bad_site_save.text)

            # 非法布尔值应返回 400
            bad_bool_save = self.client.post(
                "/api/v1/site/config",
                json={"items": [{"config_key": "site.watermark_enabled", "value": "not_bool"}]},
                headers=self.admin_headers,
            )
            self.assertEqual(bad_bool_save.status_code, 400, bad_bool_save.text)

            # 批量保存并验证 /site/public 缓存自动刷新
            save_resp = self.client.post(
                "/api/v1/site/config",
                json={
                    "items": [
                        {"config_key": "site.name", "value": "Acme Admin Platform"},
                        {"config_key": "site.watermark_enabled", "value": True},
                    ]
                },
                headers=self.admin_headers,
            )
            self.assertEqual(save_resp.status_code, 200, save_resp.text)

            pub_after = self.client.get("/api/v1/site/public").json()["data"]
            self.assertEqual(pub_after["site.name"], "Acme Admin Platform")
            self.assertIs(pub_after["site.watermark_enabled"], True)
        finally:
            self.client.delete("/api/v1/config/delete", params={"id": extra_non_site_id}, headers=self.admin_headers)
            self.client.delete(
                "/api/v1/config/delete", params={"id": extra_private_site_id}, headers=self.admin_headers
            )

    def test_04_storage_path_traversal_and_file_upload_download_avatar(self) -> None:
        # 1) LocalStorage 路径穿越校验
        storage = LocalStorage(root_dir=self._temp_dir.name)
        for bad_path in ("../etc/passwd", "2026/01/../../secret", "/etc/passwd", "", "abc\x00.png"):
            with self.assertRaises(ValueError):
                storage.resolve_path(bad_path)

        # 2) 危险扩展名、不在白名单扩展名、空文件与伪造魔数拦截
        bad_uploads: list[tuple[str, bytes, str]] = [
            ("evil.exe", b"MZ\x90\x00" + b"\x00" * 20, "application/octet-stream"),
            ("run.sh", b"#!/bin/sh\nrm -rf /\n", "text/plain"),
            ("hack.py", b"print('pwned')\n", "text/x-python"),
            ("shell.php", b"<?php system($_GET['c']); ?>", "application/x-php"),
            ("archive.rar", b"Rar!\x1a\x07\x00", "application/x-rar-compressed"),
            ("empty.png", b"", "image/png"),
            ("fake_exe.png", b"MZ\x90\x00\x03\x00\x00\x00", "image/png"),
            ("fake_script.jpg", b"#!/bin/bash\necho hi", "image/jpeg"),
            ("fake_pdf.pdf", b"not a pdf file at all", "application/pdf"),
            ("fake_zip.zip", b"not a zip file", "application/zip"),
            ("xss.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "image/svg+xml"),
            ("xss_attr.svg", b'<svg onload="alert(1)"></svg>', "image/svg+xml"),
            ("bad.txt", b"#!/usr/bin/env python3\nprint(1)", "text/plain"),
            ("binary.txt", b"\x00\x01\x02\x03binary", "text/plain"),
        ]
        for fname, content, mime in bad_uploads:
            r = self.client.post(
                "/api/v1/file/upload",
                files={"file": (fname, io.BytesIO(content), mime)},
                data={"is_public": "false"},
                headers=self.admin_headers,
            )
            self.assertEqual(r.status_code, 400, f"应拦截非法上传 {fname}: {r.text}")

        # 3) 超大文件拦截（临时修改 infra.upload_max_size_mb 或构造 1MB+ 数据验证）
        async def _get_max_mb_id() -> int:
            async with database.AsyncSessionLocal() as session:
                cfg = await session.scalar(select(SysConfig).where(SysConfig.config_key == "infra.upload_max_size_mb"))
                assert cfg is not None
                return cfg.id

        max_mb_id = self.client.portal.call(_get_max_mb_id)
        self.client.post(
            "/api/v1/config/update",
            json={"id": max_mb_id, "value": "0.001"},
            headers=self.admin_headers,
        )
        try:
            oversized_png = PNG_BYTES + b"A" * 2048
            r_over = self.client.post(
                "/api/v1/file/upload",
                files={"file": ("big.png", io.BytesIO(oversized_png), "image/png")},
                headers=self.admin_headers,
            )
            self.assertEqual(r_over.status_code, 400, r_over.text)
        finally:
            self.client.post(
                "/api/v1/config/update",
                json={"id": max_mb_id, "value": "10"},
                headers=self.admin_headers,
            )

        # 4) 合法私有文件上传（含中文文件名）与鉴权下载、公开接口 403 拦截
        priv_resp = self.client.post(
            "/api/v1/file/upload",
            files={"file": ("测试图片.png", io.BytesIO(PNG_BYTES), "image/png")},
            data={"is_public": "false", "biz_type": "report", "biz_id": "101"},
            headers=self.admin_headers,
        )
        self.assertEqual(priv_resp.status_code, 200, priv_resp.text)
        priv_data = priv_resp.json()["data"]
        priv_id = priv_data["id"]
        self.assertRegex(priv_data["storage_path"], r"^\d{4}/\d{2}/[0-9a-f]{32}\.png$")
        self.assertEqual(priv_data["sha256"], hashlib.sha256(PNG_BYTES).hexdigest())
        self.assertEqual(priv_data["size"], len(PNG_BYTES))
        self.assertFalse(priv_data["is_public"])
        self.assertEqual(priv_data["biz_type"], "report")
        self.assertEqual(priv_data["biz_id"], 101)
        self.assertTrue(re.match(rf"^/api/v1/file/download/{priv_id}$", priv_data["url"]))

        # 私有文件禁止免鉴权访问 /file/public/{id}
        self.assertEqual(self.client.get(f"/api/v1/file/public/{priv_id}").status_code, 403)
        # /file/download/{id} 未登录返回 401/422（缺少 token），已登录返回 200 原内容
        self.assertIn(self.client.get(f"/api/v1/file/download/{priv_id}").status_code, (401, 422))
        dl_resp = self.client.get(f"/api/v1/file/download/{priv_id}", headers=self.admin_headers)
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(dl_resp.content, PNG_BYTES)

        # 5) 合法公开文件上传（PDF、ZIP、安全 SVG）与免鉴权访问
        pub_resp = self.client.post(
            "/api/v1/file/upload",
            files={"file": ("doc.pdf", io.BytesIO(PDF_BYTES), "application/pdf")},
            data={"is_public": "true"},
            headers=self.admin_headers,
        )
        self.assertEqual(pub_resp.status_code, 200, pub_resp.text)
        pub_id = pub_resp.json()["data"]["id"]
        pub_dl = self.client.get(f"/api/v1/file/public/{pub_id}")
        self.assertEqual(pub_dl.status_code, 200)
        self.assertEqual(pub_dl.content, PDF_BYTES)

        svg_resp = self.client.post(
            "/api/v1/file/upload",
            files={"file": ("icon.svg", io.BytesIO(SVG_SAFE_BYTES), "image/svg+xml")},
            data={"is_public": "true"},
            headers=self.admin_headers,
        )
        self.assertEqual(svg_resp.status_code, 200, svg_resp.text)

        zip_resp = self.client.post(
            "/api/v1/file/upload",
            files={"file": ("bundle.zip", io.BytesIO(ZIP_BYTES), "application/zip")},
            data={"is_public": "false"},
            headers=self.admin_headers,
        )
        self.assertEqual(zip_resp.status_code, 200, zip_resp.text)

        # 6) 文件列表分页与过滤
        self.assertEqual(self.client.get("/api/v1/file/list", headers=self.plain_headers).status_code, 403)
        list_resp = self.client.get(
            "/api/v1/file/list",
            params={"page": 1, "page_size": 10, "is_public": True},
            headers=self.admin_headers,
        )
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        self.assertTrue(all(item["is_public"] for item in list_resp.json()["data"]))

        # 7) 普通登录用户上传头像并更新 avatar_file_id
        # 非图片不允许作为头像
        bad_avatar = self.client.post(
            "/api/v1/file/avatar",
            files={"file": ("doc.pdf", io.BytesIO(PDF_BYTES), "application/pdf")},
            headers=self.plain_headers,
        )
        self.assertEqual(bad_avatar.status_code, 400, bad_avatar.text)

        avatar_resp = self.client.post(
            "/api/v1/file/avatar",
            files={"file": ("avatar.jpg", io.BytesIO(JPEG_BYTES), "image/jpeg")},
            headers=self.plain_headers,
        )
        self.assertEqual(avatar_resp.status_code, 200, avatar_resp.text)
        avatar_data = avatar_resp.json()["data"]
        avatar_file_id = avatar_data["file_id"]
        self.assertEqual(avatar_data["url"], f"/api/v1/file/public/{avatar_file_id}")

        async def _check_user_avatar() -> int | None:
            async with database.AsyncSessionLocal() as session:
                user_obj = await session.scalar(select(User).where(User.id == self.plain_user_id))
                assert user_obj is not None
                return user_obj.avatar_file_id

        self.assertEqual(self.client.portal.call(_check_user_avatar), avatar_file_id)

        userinfo_resp = self.client.get("/api/v1/base/userinfo", headers=self.plain_headers)
        self.assertEqual(userinfo_resp.status_code, 200, userinfo_resp.text)
        self.assertEqual(userinfo_resp.json()["data"]["avatar_file_id"], avatar_file_id)

        # 8) 删除文件记录并校验磁盘物理文件已被清除
        priv_storage_path = priv_data["storage_path"]
        self.assertTrue(Path(self._temp_dir.name, priv_storage_path).is_file())
        del_resp = self.client.delete(
            "/api/v1/file/delete",
            params={"id": priv_id},
            headers=self.admin_headers,
        )
        self.assertEqual(del_resp.status_code, 200, del_resp.text)

        async def _check_deleted() -> tuple[bool, FileRecord | None]:
            exists_disk = await local_storage.exists(priv_storage_path)
            async with database.AsyncSessionLocal() as session:
                rec = await session.scalar(select(FileRecord).where(FileRecord.id == priv_id))
                return exists_disk, rec

        exists_disk, rec = self.client.portal.call(_check_deleted)
        self.assertFalse(exists_disk)
        self.assertIsNone(rec)
        self.assertEqual(
            self.client.get(f"/api/v1/file/download/{priv_id}", headers=self.admin_headers).status_code,
            404,
        )

    def test_05_builtin_dicts_match_python_enums(self) -> None:
        """校验 11 组内置数据字典键值集合与 Python 枚举定义 100% 一致。"""
        expected_enum_map = {
            "common_status": {str(m.value) for m in CommonStatus},
            "system_user_sex": {str(m.value) for m in UserSex},
            "system_menu_type": {str(m.value) for m in MenuType},
            "system_data_scope": {str(m.value) for m in DataScope},
            "system_notice_type": {str(m.value) for m in NoticeType},
            "system_login_type": {str(m.value) for m in LoginType},
            "system_login_result": {str(m.value) for m in LoginResult},
            "system_operate_type": {str(m.value) for m in OperateType},
            "infra_job_status": {str(m.value) for m in JobStatus},
            "infra_backup_status": {str(m.value) for m in BackupStatus},
            "infra_config_type": {str(m.value) for m in ConfigValueType},
        }
        resp = self.client.get("/api/v1/dict/data/all", headers=self.admin_headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        dict_map = resp.json()["data"]
        for dict_type, expected_values in expected_enum_map.items():
            self.assertIn(dict_type, dict_map)
            actual_values = {str(item["value"]) for item in dict_map[dict_type]}
            self.assertEqual(actual_values, expected_values, f"字典 {dict_type} 与枚举不一致")
