import asyncio
import json
import unittest
from decimal import Decimal
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from app.core import database
from app.core.data_scope import invalidate_permission_cache
from app.core.middlewares import flush_pending_audit_logs
from app.models.admin import Api, Dept, Role, User
from app.models.agent import AIModelConfig, AIUsageLog
from app.models.enums import CommonStatus, DataScope
from app.models.log import OperateLog
from app.services.agent.crypto import encrypt_api_key
from app.services.agent.llm_client import (
    AgentConfigError,
    AgentUpstreamError,
    LLMUsageContext,
    OpenAICompatibleClient,
    build_usage_context,
    calculate_usage_cost,
)
from app.services.agent.loopback import AgentAuditMeta, AsgiLoopbackExecutor
from app.services.agent.policy import (
    ActionRisk,
    AuthorizedToolScope,
    classify_action_risk,
    extract_ephemeral_secret,
    is_endpoint_denied,
    resolve_agent_scope,
    sanitize_tool_output_for_llm,
)
from app.services.agent.schema_normalizer import build_openai_tool_definition, normalize_tool_schema
from app.settings.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


class TestSchemaNormalizerUnit(unittest.TestCase):
    """测试 OpenAPI / Pydantic JSON Schema 清洗与扁平化逻辑。"""

    def test_expand_refs_flatten_anyof_and_strip_meta(self) -> None:
        raw_schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "CreateUserArgs",
            "type": "object",
            "additionalProperties": False,
            "$defs": {
                "DeptRef": {
                    "title": "DeptRef",
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "dept_id": {"type": "integer", "title": "Dept Id"},
                        "self_ref": {"$ref": "#/$defs/DeptRef"},
                    },
                    "required": ["dept_id"],
                }
            },
            "properties": {
                "username": {"type": "string", "title": "Username", "examples": ["alice"]},
                "nickname": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "default": None,
                    "description": "可选昵称",
                },
                "dept": {"$ref": "#/$defs/DeptRef"},
            },
            "required": ["username"],
        }

        tool_def = build_openai_tool_definition("create_user", "创建用户", raw_schema)
        params = tool_def["function"]["parameters"]

        self.assertEqual(tool_def["type"], "function")
        self.assertEqual(tool_def["function"]["name"], "create_user")
        self.assertNotIn("$defs", params)
        self.assertNotIn("$schema", params)
        self.assertNotIn("additionalProperties", params)
        self.assertNotIn("title", params)
        self.assertEqual(params["properties"]["nickname"]["type"], "string")
        self.assertEqual(params["properties"]["nickname"]["description"], "可选昵称")
        self.assertEqual(params["properties"]["dept"]["properties"]["dept_id"]["type"], "integer")
        self.assertEqual(params["properties"]["dept"]["properties"]["self_ref"], {"type": "object"})
        self.assertEqual(params["required"], ["username"])

        empty_cleaned = normalize_tool_schema({"type": "object", "properties": {}, "required": []})
        self.assertNotIn("required", empty_cleaned)


class TestAgentPolicyUnit(unittest.TestCase):
    """测试权限裁剪、黑名单模板匹配、风险分级、出站脱敏与阅后即焚剥离。"""

    def test_denied_endpoints_and_superuser_boundary(self) -> None:
        self.assertTrue(is_endpoint_denied("POST", "/api/v1/base/access_token"))
        self.assertTrue(is_endpoint_denied("POST", "/api/v1/backup/restore"))
        self.assertTrue(is_endpoint_denied("GET", "/api/v1/file/download/123"))
        self.assertFalse(is_endpoint_denied("GET", "/api/v1/user/list"))

        super_scope = AuthorizedToolScope(user_id=1, is_superuser=True, allowed_apis=frozenset())
        self.assertFalse(super_scope.can_call("POST", "/api/v1/backup/restore"))
        self.assertFalse(super_scope.can_call("GET", "/api/v1/file/download/99"))
        self.assertTrue(super_scope.can_call("POST", "/api/v1/user/create"))

        normal_scope = AuthorizedToolScope(
            user_id=2,
            is_superuser=False,
            allowed_apis=frozenset({("GET", "/api/v1/user/list")}),
        )
        self.assertTrue(normal_scope.can_call("GET", "/api/v1/user/list"))
        self.assertFalse(normal_scope.can_call("POST", "/api/v1/user/create"))

    def test_risk_classification_and_invalid_method(self) -> None:
        self.assertEqual(classify_action_risk("GET", "/api/v1/user/list"), ActionRisk.READ)
        self.assertEqual(classify_action_risk("POST", "/api/v1/user/create"), ActionRisk.WRITE)
        self.assertEqual(classify_action_risk("DELETE", "/api/v1/user/delete"), ActionRisk.DESTRUCTIVE)
        self.assertEqual(classify_action_risk("POST", "/api/v1/user/batch_delete"), ActionRisk.DESTRUCTIVE)
        self.assertEqual(classify_action_risk("POST", "/api/v1/user/reset_password"), ActionRisk.DESTRUCTIVE)
        self.assertEqual(classify_action_risk("POST", "/api/v1/ai-model/create"), ActionRisk.DESTRUCTIVE)

        with self.assertRaises(ValueError):
            classify_action_risk("TRACE", "/api/v1/user/list")

    def test_sanitize_and_extract_ephemeral_secret(self) -> None:
        raw = {
            "username": "alice",
            "password": "secret",
            "Authorization": "Bearer xyz",
            "nested": [{"api_key": "AIza123", "ok": True}],
        }
        cleaned = sanitize_tool_output_for_llm(raw)
        self.assertEqual(cleaned["password"], "***")
        self.assertEqual(cleaned["Authorization"], "***")
        self.assertEqual(cleaned["nested"][0]["api_key"], "***")
        self.assertTrue(cleaned["nested"][0]["ok"])

        resp_payload = {"code": 200, "msg": "密码已重置", "data": {"new_password": "TmpPassword!99"}}
        snapshot, secret_card = extract_ephemeral_secret("reset_user_password", resp_payload)
        self.assertIsNotNone(secret_card)
        assert secret_card is not None
        self.assertEqual(secret_card["value"], "TmpPassword!99")
        self.assertNotIn("TmpPassword!99", str(snapshot))
        self.assertIn("阅后即焚", snapshot["data"]["new_password"])


class TestAgentPhase2Integration(unittest.TestCase):
    """Phase 2 集成测试：ASGI 环回权限与日志溯源、流式推理客户端与 ai_usage_log 计量落库。"""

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

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        cls._key_patcher.stop()

    @classmethod
    def _login(cls, username: str, password: str) -> str:
        resp = cls.client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    def test_decimal_cost_calculation(self) -> None:
        cost = calculate_usage_cost(
            prompt_tokens=1500,
            completion_tokens=800,
            input_price_per_million=Decimal("0.3000"),
            output_price_per_million=Decimal("2.5000"),
        )
        # (1500 * 0.3 + 800 * 2.5) / 1_000_000 = 2450 / 1_000_000 = 0.002450
        self.assertEqual(cost, Decimal("0.002450"))

    def test_loopback_rbac_blacklist_and_operate_log_trace(self) -> None:
        executor = AsgiLoopbackExecutor(app)

        async def _setup_readonly_user() -> tuple[User, int]:
            async with database.AsyncSessionLocal() as session:
                dept = Dept(name="环回测试部", parent_id=0)
                session.add(dept)
                await session.flush()

                list_user_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/list").limit(1)
                )
                self.assertIsNotNone(list_user_api)

                role = Role(
                    name="环回只读员",
                    code="loopback_ro",
                    data_scope=DataScope.DEPT.value,
                    status=CommonStatus.NORMAL.value,
                )
                role.apis = [list_user_api]
                session.add(role)
                await session.flush()

                user = User(
                    username="lb_ro_user",
                    email="lb_ro@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=dept.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                user.roles = [role]
                session.add(user)
                await session.commit()
                await session.refresh(user)
                invalidate_permission_cache()
                return user, dept.id

        ro_user, dept_id = asyncio.run(_setup_readonly_user())

        reset_resp = self.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": ro_user.id, "new_password": "RoUserPass!2026"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(reset_resp.status_code, 200, reset_resp.text)
        ro_token = self._login("lb_ro_user", "RoUserPass!2026")

        async def _run_loopback() -> None:
            # 1. resolve_agent_scope 裁剪验证
            async with database.AsyncSessionLocal() as session:
                scope = await resolve_agent_scope(session, ro_user)
                self.assertTrue(scope.can_call("GET", "/api/v1/user/list"))
                self.assertFalse(scope.can_call("POST", "/api/v1/user/create"))

            meta = AgentAuditMeta(
                conversation_id=42,
                message_id=108,
                approval_uid="uid-phase2-test",
                model_code="gemini-2.5-flash",
                tool_name="create_user",
                user_prompt_excerpt="新增用户 lb_created_by_ai",
            )

            # 2. 超管环回黑名单接口也被硬拦截 403
            denied_res = await executor.call(
                method="POST",
                path="/api/v1/backup/restore",
                user_token=self.admin_token,
                trace_id="trace-denied-1",
                agent_meta=meta,
            )
            self.assertEqual(denied_res.status_code, 403)
            self.assertFalse(denied_res.ok)

            # 3. 普通只读账号环回调用无权写接口返回 403
            ro_write_res = await executor.call(
                method="POST",
                path="/api/v1/user/create",
                user_token=ro_token,
                trace_id="trace-ro-deny-1",
                agent_meta=meta,
                json_body={
                    "username": "should_fail",
                    "email": "should_fail@example.com",
                    "password": "StrongPass!2026",
                },
            )
            self.assertEqual(ro_write_res.status_code, 403)

            # 4. 超管合法环回写接口 -> 200 且 OperateLog 含 [AI助手] 与 trace_id + extra.ai_agent
            ok_res = await executor.call(
                method="POST",
                path="/api/v1/user/create",
                user_token=self.admin_token,
                trace_id="trace-ai-create-001",
                agent_meta=meta,
                json_body={
                    "username": "lb_created_by_ai",
                    "nickname": "AI环回创建用户",
                    "email": "lb_ai@example.com",
                    "password": "StrongPass!2026",
                    "dept_id": dept_id,
                },
            )
            self.assertEqual(ok_res.status_code, 200, ok_res.json_body)
            self.assertTrue(ok_res.ok)

            async with database.AsyncSessionLocal() as session:
                op_log = await session.scalar(
                    select(OperateLog)
                    .where(OperateLog.trace_id == "trace-ai-create-001")
                    .order_by(OperateLog.id.desc())
                    .limit(1)
                )
                self.assertIsNotNone(op_log)
                self.assertTrue(op_log.action.startswith("[AI助手]"))
                self.assertEqual((op_log.extra or {})["ai_agent"]["approval_uid"], "uid-phase2-test")
                self.assertEqual((op_log.extra or {})["ai_agent"]["model_code"], "gemini-2.5-flash")

        asyncio.run(_run_loopback())
        self.client.portal.call(flush_pending_audit_logs)

    def test_llm_client_streaming_usage_errors_abort_and_proxy_isolation(self) -> None:
        async def _setup_models() -> tuple[AIModelConfig, AIModelConfig, User]:
            async with database.AsyncSessionLocal() as session:
                dept = Dept(name="财务部_P2计量", parent_id=0)
                session.add(dept)
                await session.flush()

                admin = await session.scalar(select(User).where(User.username == "admin").limit(1))
                assert admin is not None
                admin.dept_id = dept.id

                remote_model = AIModelConfig(
                    code="p2-gemini-flash",
                    name="P2 Gemini Flash",
                    provider_type="gemini_openai",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    model_name="gemini-2.5-flash",
                    api_key_encrypted=encrypt_api_key("AIzaSyP2MockKey"),
                    api_key_masked="AIza****kKey",
                    is_local=False,
                    use_proxy=True,
                    input_price_per_million=Decimal("0.3000"),
                    output_price_per_million=Decimal("2.5000"),
                    currency="USD",
                )
                local_model = AIModelConfig(
                    code="p2-ollama-local",
                    name="P2 Ollama Local",
                    provider_type="ollama",
                    base_url="http://127.0.0.1:11434/v1",
                    model_name="qwen2.5:14b",
                    api_key_encrypted=None,
                    is_local=True,
                    use_proxy=True,
                    input_price_per_million=Decimal("0.0000"),
                    output_price_per_million=Decimal("0.0000"),
                    currency="CNY",
                )
                session.add_all([remote_model, local_model])
                await session.commit()
                await session.refresh(remote_model)
                await session.refresh(local_model)
                await session.refresh(admin)
                return remote_model, local_model, admin

        remote_model, local_model, admin = asyncio.run(_setup_models())

        async def _verify_streaming() -> None:
            async with database.AsyncSessionLocal() as session:
                usage_ctx_ok = await build_usage_context(
                    session, admin, trace_id="trace-llm-ok", conversation_id=10, message_id=20
                )
                self.assertEqual(usage_ctx_ok.dept_name, "财务部_P2计量")

            # 1. 代理隔离检查
            client_default = OpenAICompatibleClient()
            with patch.object(settings, "AI_PROXY_URL", "http://127.0.0.1:7890"):
                self.assertEqual(
                    client_default._build_client_kwargs(remote_model).get("proxy"), "http://127.0.0.1:7890"
                )
                local_kwargs = client_default._build_client_kwargs(local_model)
                self.assertIs(local_kwargs.get("trust_env"), False)
                self.assertNotIn("proxy", local_kwargs)

            # 2. 非本地模型缺少 API Key -> Fail-Fast AgentConfigError
            broken_model = AIModelConfig(
                code="broken-remote",
                name="Broken",
                provider_type="openai_compatible",
                base_url="https://api.example.com/v1",
                model_name="x",
                api_key_encrypted=None,
                is_local=False,
            )
            with self.assertRaises(AgentConfigError):
                async for _ in client_default.stream_chat(
                    model_config=broken_model,
                    messages=[{"role": "user", "content": "hi"}],
                    usage_ctx=usage_ctx_ok,
                ):
                    pass

            # 3. 分片 tool_calls + text_delta + usage 正常流式解析并写入 ai_usage_log(success)
            sse_chunks = [
                {"choices": [{"delta": {"content": "正在"}}]},
                {"choices": [{"delta": {"content": "查询"}}]},
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "tc_1",
                                        "function": {"name": "search_users", "arguments": '{"user'},
                                    }
                                ]
                            }
                        }
                    ]
                },
                {
                    "choices": [
                        {
                            "delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'name": "admin"}'}}]},
                            "finish_reason": "tool_calls",
                        }
                    ]
                },
                {"usage": {"prompt_tokens": 1000, "completion_tokens": 400}},
            ]
            sse_bytes = (
                "".join(f"data: {json.dumps(item, ensure_ascii=False)}\n\n" for item in sse_chunks) + "data: [DONE]\n\n"
            ).encode("utf-8")

            ok_transport = httpx.MockTransport(
                lambda req: httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse_bytes)
            )
            ok_client = OpenAICompatibleClient(transport=ok_transport)
            events = [
                chunk
                async for chunk in ok_client.stream_chat(
                    model_config=remote_model,
                    messages=[{"role": "user", "content": "查 admin"}],
                    usage_ctx=usage_ctx_ok,
                )
            ]
            texts = "".join(e.text for e in events if e.kind == "text_delta")
            tcs = [e for e in events if e.kind == "tool_call_complete"]
            self.assertEqual(texts, "正在查询")
            self.assertEqual(len(tcs), 1)
            self.assertEqual(tcs[0].tool_name, "search_users")
            self.assertEqual(tcs[0].tool_arguments, {"username": "admin"})
            self.assertIsNone(tcs[0].tool_extra_content)

            # 3b. Gemini OpenAI 兼容端点携带 extra_content.google.thought_signature 时必须原样保留
            gemini_sig = {"google": {"thought_signature": "sig-demo-gemini-2.5-flash"}}
            gemini_sse = (
                "data: "
                + json.dumps(
                    {
                        "choices": [
                            {
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "id": "call_gemini_1",
                                            "type": "function",
                                            "extra_content": gemini_sig,
                                            "function": {
                                                "name": "discover_admin_apis",
                                                "arguments": '{"domain":"operatelog"}',
                                            },
                                        }
                                    ]
                                },
                                "finish_reason": "stop",
                            }
                        ]
                    },
                    ensure_ascii=False,
                )
                + "\n\ndata: [DONE]\n\n"
            ).encode("utf-8")
            gemini_client = OpenAICompatibleClient(
                transport=httpx.MockTransport(
                    lambda req: httpx.Response(
                        200,
                        headers={"content-type": "text/event-stream"},
                        content=gemini_sse,
                    )
                )
            )
            gemini_events = [
                chunk
                async for chunk in gemini_client.stream_chat(
                    model_config=remote_model,
                    messages=[{"role": "user", "content": "查操作日志"}],
                    usage_ctx=LLMUsageContext(
                        trace_id="trace-llm-gemini-sig",
                        user_id=admin.id,
                        username=admin.username,
                        dept_id=usage_ctx_ok.dept_id,
                        dept_name=usage_ctx_ok.dept_name,
                    ),
                )
            ]
            gemini_tcs = [e for e in gemini_events if e.kind == "tool_call_complete"]
            self.assertEqual(len(gemini_tcs), 1)
            self.assertEqual(gemini_tcs[0].tool_extra_content, gemini_sig)

            # 4. 上游 HTTP 500 -> 抛 AgentUpstreamError 且写入 ai_usage_log(status='error')
            err_transport = httpx.MockTransport(lambda req: httpx.Response(500, text="upstream boom"))
            err_client = OpenAICompatibleClient(transport=err_transport)
            usage_ctx_err = LLMUsageContext(
                trace_id="trace-llm-err",
                user_id=admin.id,
                username=admin.username,
                dept_id=usage_ctx_ok.dept_id,
                dept_name=usage_ctx_ok.dept_name,
            )
            with self.assertRaises(AgentUpstreamError) as ctx_exc:
                async for _ in err_client.stream_chat(
                    model_config=remote_model,
                    messages=[{"role": "user", "content": "hi"}],
                    usage_ctx=usage_ctx_err,
                ):
                    pass
            self.assertEqual(ctx_exc.exception.status_code, 500)

            # 5. CancelledError 中断 -> 写入 ai_usage_log(status='aborted')
            usage_ctx_abort = LLMUsageContext(
                trace_id="trace-llm-abort",
                user_id=admin.id,
                username=admin.username,
                dept_id=usage_ctx_ok.dept_id,
                dept_name=usage_ctx_ok.dept_name,
            )

            class _SlowStream(httpx.AsyncByteStream):
                async def __aiter__(self):
                    yield b'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
                    await asyncio.sleep(5)

            abort_transport = httpx.MockTransport(
                lambda req: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_SlowStream())
            )
            abort_client = OpenAICompatibleClient(transport=abort_transport)

            async def _consume_and_cancel() -> None:
                async for _ in abort_client.stream_chat(
                    model_config=local_model,
                    messages=[{"role": "user", "content": "slow"}],
                    usage_ctx=usage_ctx_abort,
                ):
                    raise asyncio.CancelledError

            with self.assertRaises(asyncio.CancelledError):
                await _consume_and_cancel()

            # 核查 3 条计量流水落库准确性
            async with database.AsyncSessionLocal() as session:
                log_ok = await session.scalar(select(AIUsageLog).where(AIUsageLog.trace_id == "trace-llm-ok").limit(1))
                self.assertIsNotNone(log_ok)
                self.assertEqual(log_ok.status, "success")
                self.assertEqual(log_ok.dept_name, "财务部_P2计量")
                self.assertEqual(log_ok.total_tokens, 1400)
                # (1000 * 0.3 + 400 * 2.5) / 1_000_000 = 0.001300
                self.assertEqual(log_ok.cost_amount, Decimal("0.001300"))

                log_err = await session.scalar(
                    select(AIUsageLog).where(AIUsageLog.trace_id == "trace-llm-err").limit(1)
                )
                self.assertIsNotNone(log_err)
                self.assertEqual(log_err.status, "error")

                log_abort = await session.scalar(
                    select(AIUsageLog).where(AIUsageLog.trace_id == "trace-llm-abort").limit(1)
                )
                self.assertIsNotNone(log_abort)
                self.assertEqual(log_abort.status, "aborted")
                self.assertEqual(log_abort.cost_amount, Decimal("0.000000"))

        asyncio.run(_verify_streaming())
