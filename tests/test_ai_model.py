import asyncio
import unittest
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from app.core import database
from app.core.data_scope import invalidate_permission_cache
from app.core.middlewares import HttpAuditLogMiddleware, RequestContextMiddleware, flush_pending_audit_logs
from app.core.operate_log import record_operate_log
from app.models.admin import Api, AuditLog, Dept, Role, User
from app.models.agent import AIModelConfig
from app.models.enums import CommonStatus, DataScope, OperateType
from app.models.log import OperateLog
from app.services.agent.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from app.settings.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


class TestAgentCryptoUnit(unittest.TestCase):
    """测试模型密钥 Fernet 加解密与 Fail-Fast 行为。"""

    def test_encrypt_decrypt_and_mask(self) -> None:
        key = Fernet.generate_key().decode("utf-8")
        with patch.object(settings, "AI_ENCRYPTION_KEY", key):
            cipher = encrypt_api_key("AIzaSyTestSecretKey12345")
            self.assertNotEqual(cipher, "AIzaSyTestSecretKey12345")
            self.assertEqual(decrypt_api_key(cipher), "AIzaSyTestSecretKey12345")

        self.assertEqual(mask_api_key("AIzaSyTestSecretKey12345"), "AIza****2345")
        self.assertEqual(mask_api_key("short"), "****")
        self.assertEqual(mask_api_key(""), "")

    def test_missing_or_invalid_key_fail_fast(self) -> None:
        with patch.object(settings, "AI_ENCRYPTION_KEY", ""):
            with self.assertRaises(RuntimeError):
                encrypt_api_key("secret-value")

        with patch.object(settings, "AI_ENCRYPTION_KEY", "not-a-valid-fernet-key"):
            with self.assertRaises(RuntimeError):
                decrypt_api_key("dummy-cipher")


class TestAIModelAndPhase1Security(unittest.TestCase):
    """Phase 1 集成测试：AI 模型管理 CRUD、密钥脱敏、连通性探测及存量安全加固。"""

    @classmethod
    def setUpClass(cls) -> None:
        reset_test_database()
        seed_test_database()
        cls.fernet_key = Fernet.generate_key().decode("utf-8")
        cls._key_patcher = patch.object(settings, "AI_ENCRYPTION_KEY", cls.fernet_key)
        cls._key_patcher.start()
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login("admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        cls._key_patcher.stop()

    @classmethod
    def _login(cls, username: str, password: str) -> str:
        resp = cls.client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    def _create_model(self, payload: dict[str, Any]) -> Any:
        return self.client.post("/api/v1/ai-model/create", json=payload, headers=self.admin_headers)

    def test_ai_model_crud_default_mutex_and_secret_protection(self) -> None:
        # 1. 创建第一个默认外部模型
        resp1 = self._create_model(
            {
                "code": "gemini-2.5-flash",
                "name": "Gemini 2.5 Flash",
                "provider_type": "gemini_openai",
                "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
                "model_name": "gemini-2.5-flash",
                "api_key": "AIzaSyGeminiSecretKey9999",
                "is_local": False,
                "use_proxy": True,
                "admin_only": False,
                "supports_tools": True,
                "temperature": 0.2,
                "max_tokens": 4096,
                "input_price_per_million": 0.3,
                "output_price_per_million": 2.5,
                "currency": "USD",
                "timeout_seconds": 120,
                "is_default": True,
                "status": CommonStatus.NORMAL.value,
                "sort": 1,
                "remark": "主力快响应模型",
            }
        )
        self.assertEqual(resp1.status_code, 200, resp1.text)
        m1 = resp1.json()["data"]
        self.assertEqual(m1["base_url"], "https://generativelanguage.googleapis.com/v1beta/openai")
        self.assertNotIn("api_key_encrypted", m1)
        self.assertNotIn("api_key", m1)
        self.assertTrue(m1["has_api_key"])
        self.assertEqual(m1["api_key_masked"], "AIza****9999")
        self.assertTrue(m1["is_default"])

        # 2. 创建第二个默认本地免密模型，验证默认模型互斥切换
        resp2 = self._create_model(
            {
                "code": "local-qwen2.5-14b",
                "name": "Qwen2.5 14B 本地",
                "provider_type": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model_name": "qwen2.5:14b",
                "is_local": True,
                "use_proxy": False,
                "admin_only": True,
                "supports_tools": True,
                "temperature": 0.2,
                "max_tokens": 4096,
                "input_price_per_million": 0,
                "output_price_per_million": 0,
                "currency": "CNY",
                "timeout_seconds": 120,
                "is_default": True,
                "status": CommonStatus.NORMAL.value,
                "sort": 2,
                "remark": "内网本地备份",
            }
        )
        self.assertEqual(resp2.status_code, 200, resp2.text)
        m2 = resp2.json()["data"]
        self.assertFalse(m2["has_api_key"])
        self.assertTrue(m2["is_default"])

        get_m1 = self.client.get("/api/v1/ai-model/get", params={"id": m1["id"]}, headers=self.admin_headers)
        self.assertEqual(get_m1.status_code, 200, get_m1.text)
        self.assertFalse(get_m1.json()["data"]["is_default"])

        # 3. 更新模型 1 且 api_key 留空 -> 必须保留原密文
        upd_resp = self.client.post(
            "/api/v1/ai-model/update",
            json={
                "id": m1["id"],
                "code": "gemini-2.5-flash",
                "name": "Gemini 2.5 Flash Updated",
                "provider_type": "gemini_openai",
                "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                "model_name": "gemini-2.5-flash",
                "api_key": "",
                "is_local": False,
                "use_proxy": True,
                "admin_only": False,
                "supports_tools": True,
                "temperature": 0.3,
                "max_tokens": 4096,
                "input_price_per_million": 0.3,
                "output_price_per_million": 2.5,
                "currency": "USD",
                "timeout_seconds": 120,
                "is_default": False,
                "status": CommonStatus.NORMAL.value,
                "sort": 1,
                "remark": "更新备注",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(upd_resp.status_code, 200, upd_resp.text)
        self.assertEqual(upd_resp.json()["data"]["api_key_masked"], "AIza****9999")

        self.client.portal.call(flush_pending_audit_logs)

        async def _check_db_and_log() -> None:
            async with database.AsyncSessionLocal() as session:
                db_m1 = await session.scalar(select(AIModelConfig).where(AIModelConfig.id == m1["id"]))
                self.assertIsNotNone(db_m1)
                self.assertEqual(decrypt_api_key(db_m1.api_key_encrypted or ""), "AIzaSyGeminiSecretKey9999")
                op_log = await session.scalar(
                    select(OperateLog)
                    .where(OperateLog.type == "ai_model", OperateLog.sub_type == OperateType.UPDATE.value)
                    .order_by(OperateLog.id.desc())
                    .limit(1)
                )
                self.assertIsNotNone(op_log)
                extra_str = str(op_log.extra or {})
                self.assertNotIn("api_key_encrypted", extra_str)
                self.assertNotIn("AIzaSyGeminiSecretKey9999", extra_str)

                audit_create = await session.scalar(
                    select(AuditLog)
                    .where(AuditLog.path == "/api/v1/ai-model/create")
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
                self.assertIsNotNone(audit_create)
                self.assertNotIn("AIzaSyGeminiSecretKey9999", str(audit_create.request_args or {}))
                self.assertNotIn("AIzaSyGeminiSecretKey9999", str(audit_create.response_body or {}))

        asyncio.run(_check_db_and_log())

        # 4. 软删除默认模型 m2 后允许再次创建默认模型
        del_resp = self.client.delete("/api/v1/ai-model/delete", params={"id": m2["id"]}, headers=self.admin_headers)
        self.assertEqual(del_resp.status_code, 200, del_resp.text)

        re_resp = self._create_model(
            {
                "code": "local-qwen2.5-14b",
                "name": "Qwen2.5 14B Re-created",
                "provider_type": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model_name": "qwen2.5:14b",
                "is_local": True,
                "use_proxy": False,
                "is_default": True,
                "status": CommonStatus.NORMAL.value,
            }
        )
        self.assertEqual(re_resp.status_code, 200, re_resp.text)

        # 5. 非本地模型未传 api_key 校验失败 (422)
        bad_resp = self._create_model(
            {
                "code": "missing-key-model",
                "name": "Missing Key",
                "provider_type": "openai_compatible",
                "base_url": "https://api.example.com/v1",
                "model_name": "gpt-4o-mini",
                "is_local": False,
            }
        )
        self.assertEqual(bad_resp.status_code, 422, bad_resp.text)

    def test_connectivity_test_proxy_isolation(self) -> None:
        captured_kwargs: list[dict[str, Any]] = []

        class _FakeAsyncClient:
            def __init__(self, **kwargs: Any) -> None:
                captured_kwargs.append(kwargs)

            async def __aenter__(self) -> "_FakeAsyncClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            post = AsyncMock(
                return_value=MagicMock(
                    status_code=200,
                    json=lambda: {"choices": [{"message": {"content": "OK"}}]},
                )
            )

        with (
            patch.object(settings, "AI_PROXY_URL", "http://127.0.0.1:7890"),
            patch("app.api.v1.agent.models.httpx.AsyncClient", _FakeAsyncClient),
        ):
            r_remote = self.client.post(
                "/api/v1/ai-model/test",
                json={
                    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                    "model_name": "gemini-2.5-flash",
                    "api_key": "AIzaSyProbeKey",
                    "is_local": False,
                    "use_proxy": True,
                },
                headers=self.admin_headers,
            )
            self.assertEqual(r_remote.status_code, 200, r_remote.text)
            self.assertTrue(r_remote.json()["data"]["ok"])
            self.assertEqual(captured_kwargs[-1].get("proxy"), "http://127.0.0.1:7890")

            r_local = self.client.post(
                "/api/v1/ai-model/test",
                json={
                    "base_url": "http://127.0.0.1:11434/v1",
                    "model_name": "qwen2.5:14b",
                    "is_local": True,
                    "use_proxy": True,
                },
                headers=self.admin_headers,
            )
            self.assertEqual(r_local.status_code, 200, r_local.text)
            self.assertTrue(r_local.json()["data"]["ok"])
            self.assertIs(captured_kwargs[-1].get("trust_env"), False)
            self.assertNotIn("proxy", captured_kwargs[-1])

    def test_get_user_data_scope_and_masking(self) -> None:
        async def _setup_users() -> tuple[int, int]:
            async with database.AsyncSessionLocal() as session:
                dept_a = Dept(name="部门A_AI测试", parent_id=0)
                dept_b = Dept(name="部门B_AI测试", parent_id=0)
                session.add_all([dept_a, dept_b])
                await session.flush()

                get_user_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/get").limit(1)
                )
                self.assertIsNotNone(get_user_api)

                role_self_dept = Role(
                    name="本部门查看员_AI测试",
                    code="dept_viewer_ai_test",
                    data_scope=DataScope.DEPT.value,
                    status=CommonStatus.NORMAL.value,
                )
                role_self_dept.apis = [get_user_api]
                session.add(role_self_dept)
                await session.flush()

                user_a = User(
                    username="ai_scope_a",
                    email="alice@example.com",
                    phone="13800138000",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=dept_a.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                user_a.roles = [role_self_dept]
                user_b = User(
                    username="ai_scope_b",
                    email="bob@example.com",
                    phone="13900139000",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=dept_b.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                session.add_all([user_a, user_b])
                await session.commit()
                invalidate_permission_cache()
                return user_a.id, user_b.id

        user_a_id, user_b_id = asyncio.run(_setup_users())

        # 通过重置密码给 user_a 设置可登录密码
        reset_resp = self.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": user_a_id, "new_password": "UserPass!2026"},
            headers=self.admin_headers,
        )
        self.assertEqual(reset_resp.status_code, 200, reset_resp.text)
        user_a_headers = {"token": self._login("ai_scope_a", "UserPass!2026")}

        # 查本部门自己 -> 200 且手机/邮箱脱敏
        r_ok = self.client.get("/api/v1/user/get", params={"user_id": user_a_id}, headers=user_a_headers)
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        data_ok = r_ok.json()["data"]
        self.assertEqual(data_ok["phone"], "138****8000")
        self.assertEqual(data_ok["email"], "a***@example.com")

        # 跨部门查 user_b -> 403
        r_deny = self.client.get("/api/v1/user/get", params={"user_id": user_b_id}, headers=user_a_headers)
        self.assertEqual(r_deny.status_code, 403, r_deny.text)

    def test_sse_not_blocked_by_audit_middleware_and_agent_meta_isolation(self) -> None:
        mini_app = FastAPI()
        mini_app.add_middleware(HttpAuditLogMiddleware, methods=["GET", "POST"], exclude_paths=[])
        mini_app.add_middleware(RequestContextMiddleware)

        @mini_app.get("/sse")
        async def sse_endpoint():
            async def _gen():
                yield b'event: delta\ndata: {"content":"hello"}\n\n'
                yield b"event: done\ndata: {}\n\n"

            return StreamingResponse(_gen(), media_type="text/event-stream")

        @mini_app.post("/op-log-check")
        async def op_log_check():
            async with database.AsyncSessionLocal() as session:
                log_obj = await record_operate_log(
                    session,
                    type="ai_test",
                    sub_type=OperateType.CREATE,
                    action="创建测试记录",
                )
                return {"action": log_obj.action, "extra": log_obj.extra}

        self.client.portal.call(flush_pending_audit_logs)

        async def _verify_middlewares() -> None:
            transport = httpx.ASGITransport(app=mini_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. SSE 正常流式返回且未被缓冲阻塞
                async with client.stream("GET", "/sse") as stream_resp:
                    self.assertEqual(stream_resp.status_code, 200)
                    chunks = [chunk async for chunk in stream_resp.aiter_text()]
                    self.assertIn("hello", "".join(chunks))

                # 2. 外部客户端伪造 X-Agent-Meta 请求头不得生效
                fake_resp = await client.post("/op-log-check", headers={"X-Agent-Meta": '{"fake": true}'})
                self.assertEqual(fake_resp.status_code, 200)
                self.assertEqual(fake_resp.json()["action"], "创建测试记录")
                self.assertIsNone(fake_resp.json()["extra"])

            await flush_pending_audit_logs()

            # 3. 进程内 ASGI scope["state"]["_agent_internal_meta"] 正确注入 OperateLog 标记
            captured_body: list[bytes] = []

            async def _receive() -> dict[str, Any]:
                return {"type": "http.request", "body": b"", "more_body": False}

            async def _send(message: dict[str, Any]) -> None:
                if message["type"] == "http.response.body":
                    captured_body.append(message.get("body", b""))

            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": "/op-log-check",
                "raw_path": b"/op-log-check",
                "query_string": b"",
                "headers": [],
                "state": {"_agent_internal_meta": {"conversation_id": 7, "model_code": "gemini-2.5-flash"}},
            }
            await mini_app(scope, _receive, _send)
            await flush_pending_audit_logs()
            raw = b"".join(captured_body).decode("utf-8")
            self.assertIn("[AI助手] 创建测试记录", raw)
            self.assertIn("gemini-2.5-flash", raw)

        asyncio.run(_verify_middlewares())
