import asyncio
import io
import json
import unittest
from decimal import Decimal
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pydantic import ValidationError
from sqlalchemy import select

from app import app
from app.controllers.config import config_controller
from app.core import database
from app.core.data_scope import invalidate_permission_cache
from app.core.middlewares import flush_pending_audit_logs
from app.core.rate_limit import rate_limiter
from app.models.admin import Api, Dept, Role, User
from app.models.agent import AIActionApproval, AIMessage, AIModelConfig
from app.models.config import SysConfig
from app.models.enums import CommonStatus, DataScope
from app.models.log import OperateLog
from app.schemas.agent import (
    AgentApprovalConfirmIn,
    AgentExecutionMode,
    AgentPageContext,
)
from app.services.agent.crypto import encrypt_api_key
from app.services.agent.llm_client import LLMStreamChunk
from app.services.agent.orchestrator import (
    AgentOrchestrator,
    build_system_prompt,
)
from app.services.agent.policy import ActionRisk, AuthorizedToolScope
from app.services.agent.tool_registry import (
    TOOL_SPEC_MAP,
    _parse_raw_roster_text,
    _parse_xlsx_bytes,
    build_suggestions,
    discover_admin_apis,
    get_available_tools,
    resolve_tool_risk,
)
from app.settings.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    cur_event = ""
    for line in raw_text.replace("\r\n", "\n").splitlines():
        if line.startswith("event:"):
            cur_event = line[6:].strip()
        elif line.startswith("data:") and cur_event:
            payload = json.loads(line[5:].strip())
            events.append((cur_event, payload))
            cur_event = ""
    return events


def _build_xlsx_bytes(headers: list[str], rows: list[list[str]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


class _ScriptedLLMClient:
    """按预设脚本返回分片的 Mock LLM 客户端，用于端到端确定性验证 ReAct 状态机。"""

    def __init__(self, steps: list[list[LLMStreamChunk]]) -> None:
        self._steps = list(steps)
        self.received_messages: list[list[dict]] = []

    async def stream_chat(self, *, model_config, messages, tools, usage_ctx):
        self.received_messages.append(messages)
        if not self._steps:
            yield LLMStreamChunk(kind="text_delta", text="完成")
            yield LLMStreamChunk(kind="usage", prompt_tokens=10, completion_tokens=5)
            yield LLMStreamChunk(kind="finish", finish_reason="stop")
            return
        chunks = self._steps.pop(0)
        for chunk in chunks:
            yield chunk


class TestAgentPhase3Unit(unittest.TestCase):
    """Phase 3 纯函数单元测试（不依赖数据库）。"""

    def test_system_prompt_guardrails_and_bundled_questioning(self) -> None:
        dummy_user = User(id=1, username="tester", email="t@example.com", password="x", is_superuser=False)
        prompt = build_system_prompt(
            current_user=dummy_user,
            execution_mode=AgentExecutionMode.CONFIRM_WRITE,
            page_context=AgentPageContext(
                route_path="/system/user", page_name="用户管理", dept_id=3, selected_ids=[1, 2]
            ),
            attachments=[
                {
                    "file_id": "a" * 32,
                    "filename": "staff.xlsx",
                    "size": 1024,
                    "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                }
            ],
        )
        self.assertIn("业务聚焦护栏", prompt)
        self.assertIn("一次性打包追问", prompt)
        self.assertIn("智能分段审批", prompt)
        self.assertIn("用户管理", prompt)
        self.assertIn("staff.xlsx", prompt)

    def test_readonly_approval_forbids_edited_payload(self) -> None:
        ok = AgentApprovalConfirmIn(decision="approve")
        self.assertEqual(ok.decision, "approve")
        with self.assertRaises(ValidationError):
            AgentApprovalConfirmIn.model_validate({"decision": "approve", "edited_payload": {"username": "hacked"}})

    def test_risk_and_tool_scope_pruning(self) -> None:
        ro_scope = AuthorizedToolScope(
            user_id=2,
            is_superuser=False,
            allowed_apis=frozenset({("GET", "/api/v1/user/list")}),
        )
        ro_tool_names = {s.name for s in get_available_tools(ro_scope, AgentExecutionMode.CONFIRM_WRITE)}
        self.assertIn("search_users", ro_tool_names)
        self.assertNotIn("create_user", ro_tool_names)
        self.assertNotIn("delete_user", ro_tool_names)

        super_scope = AuthorizedToolScope(user_id=1, is_superuser=True, allowed_apis=frozenset())
        safe_names = {s.name for s in get_available_tools(super_scope, AgentExecutionMode.SAFE_READONLY)}
        self.assertIn("search_users", safe_names)
        self.assertNotIn("create_user", safe_names)

        batch_spec = TOOL_SPEC_MAP["batch_update_user_status"]
        risk_disable, _, _ = resolve_tool_risk(batch_spec, {"user_ids": [2], "status": 1})
        risk_enable, _, _ = resolve_tool_risk(batch_spec, {"user_ids": [2], "status": 0})
        self.assertEqual(risk_disable, ActionRisk.DESTRUCTIVE)
        self.assertEqual(risk_enable, ActionRisk.WRITE)

        discovered = discover_admin_apis(app, super_scope, keyword="backup")
        paths = {(d["method"], d["path"]) for d in discovered}
        self.assertNotIn(("POST", "/api/v1/backup/restore"), paths)

        ro_suggestions = build_suggestions(ro_scope, "/system/user")
        self.assertGreaterEqual(len(ro_suggestions), 2)
        self.assertLessEqual(len(ro_suggestions), 4)
        self.assertNotIn("批量导入新员工", {s.label for s in ro_suggestions})

    def test_parse_xlsx_and_raw_roster_text(self) -> None:
        xlsx_bytes = _build_xlsx_bytes(
            ["邮箱", "姓名", "初始密码", "用户名"],
            [["zs@example.com", "张三", "InitPass!1", "zhangsan"]],
        )
        headers, records = _parse_xlsx_bytes(xlsx_bytes)
        self.assertEqual(headers, ["邮箱", "姓名", "初始密码", "用户名"])
        self.assertEqual(records[0]["用户名"], "zhangsan")

        kv_text = (
            "用户名: lisi, 姓名: 李四, 邮箱: lisi@example.com, 初始密码: InitPass!2\n"
            "用户名: wangwu, 姓名: 王五, 邮箱: ww@example.com, 初始密码: InitPass!3"
        )
        _, kv_rows = _parse_raw_roster_text(kv_text)
        self.assertEqual(len(kv_rows), 2)
        self.assertEqual(kv_rows[1]["邮箱"], "ww@example.com")

        tsv_text = "用户名\t邮箱\t密码\nniu\tniu@example.com\tInitPass!4"
        _, tsv_rows = _parse_raw_roster_text(tsv_text)
        self.assertEqual(tsv_rows[0]["用户名"], "niu")


class TestAgentPhase3Integration(unittest.TestCase):
    """Phase 3 全流程集成测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        reset_test_database()
        seed_test_database()
        rate_limiter.reset()
        cls._tmpdir = TemporaryDirectory()
        cls.fernet_key = Fernet.generate_key().decode("utf-8")
        cls._key_patcher = patch.object(settings, "AI_ENCRYPTION_KEY", cls.fernet_key)
        cls._dir_patcher = patch.object(settings, "AI_TEMP_DIR", cls._tmpdir.name)
        cls._key_patcher.start()
        cls._dir_patcher.start()
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login("admin", TEST_ADMIN_PASSWORD)

        async def _setup() -> tuple[int, int, int, int]:
            async with database.AsyncSessionLocal() as session:
                dept = Dept(name="P3测试财务部", parent_id=0)
                session.add(dept)
                await session.flush()

                admin = await session.scalar(select(User).where(User.username == "admin").limit(1))
                assert admin is not None
                admin.dept_id = dept.id

                list_user_api = await session.scalar(
                    select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/list").limit(1)
                )
                assert list_user_api is not None
                ro_role = Role(
                    name="P3普通只读",
                    code="p3_ro",
                    data_scope=DataScope.DEPT.value,
                    status=CommonStatus.NORMAL.value,
                )
                ro_role.apis = [list_user_api]
                session.add(ro_role)
                await session.flush()

                normal_user = User(
                    username="p3_normal",
                    email="p3_normal@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=dept.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                normal_user.roles = [ro_role]
                session.add(normal_user)

                normal_model = AIModelConfig(
                    code="p3-flash",
                    name="P3 Flash",
                    provider_type="openai_compatible",
                    base_url="http://127.0.0.1:18080/v1",
                    model_name="flash",
                    api_key_encrypted=encrypt_api_key("mock-key-flash"),
                    api_key_masked="mock****lash",
                    is_local=False,
                    admin_only=False,
                    is_default=True,
                    status=CommonStatus.NORMAL.value,
                    input_price_per_million=Decimal("0.3000"),
                    output_price_per_million=Decimal("2.5000"),
                    currency="USD",
                )
                pro_model = AIModelConfig(
                    code="p3-pro-admin",
                    name="P3 Pro (Admin)",
                    provider_type="openai_compatible",
                    base_url="http://127.0.0.1:18080/v1",
                    model_name="pro",
                    api_key_encrypted=encrypt_api_key("mock-key-pro"),
                    api_key_masked="mock****-pro",
                    is_local=False,
                    admin_only=True,
                    is_default=False,
                    status=CommonStatus.NORMAL.value,
                )
                session.add_all([normal_model, pro_model])
                await session.commit()
                await session.refresh(normal_user)
                await session.refresh(normal_model)
                await session.refresh(pro_model)
                invalidate_permission_cache()
                return dept.id, normal_user.id, normal_model.id, pro_model.id

        cls.dept_id, cls.normal_user_id, cls.flash_id, cls.pro_id = asyncio.run(_setup())
        r = cls.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": cls.normal_user_id, "new_password": "P3NormalPass!2026"},
            headers={"token": cls.admin_token},
        )
        assert r.status_code == 200, r.text
        cls.normal_token = cls._login("p3_normal", "P3NormalPass!2026")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        cls._dir_patcher.stop()
        cls._key_patcher.stop()
        cls._tmpdir.cleanup()

    @classmethod
    def _login(cls, username: str, password: str) -> str:
        resp = cls.client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    def test_01_admin_only_model_filter_and_suggestions(self) -> None:
        admin_models = self.client.get("/api/v1/agent/models/available", headers={"token": self.admin_token})
        self.assertEqual(admin_models.status_code, 200)
        self.assertEqual({m["code"] for m in admin_models.json()["data"]}, {"p3-flash", "p3-pro-admin"})

        normal_models = self.client.get("/api/v1/agent/models/available", headers={"token": self.normal_token})
        self.assertEqual(normal_models.status_code, 200)
        self.assertEqual({m["code"] for m in normal_models.json()["data"]}, {"p3-flash"})

        # 普通用户强行指定 admin_only 模型 -> 403
        deny_resp = self.client.post(
            "/api/v1/agent/conversations",
            json={"title": "越权选模型", "model_config_id": self.pro_id},
            headers={"token": self.normal_token},
        )
        self.assertEqual(deny_resp.status_code, 403)

        # suggestions 随权限与页面变化
        admin_sugg = self.client.get(
            "/api/v1/agent/suggestions", params={"route_path": "/system/user"}, headers={"token": self.admin_token}
        )
        normal_sugg = self.client.get(
            "/api/v1/agent/suggestions", params={"route_path": "/system/user"}, headers={"token": self.normal_token}
        )
        self.assertEqual(admin_sugg.status_code, 200)
        self.assertEqual(normal_sugg.status_code, 200)
        self.assertIn("批量导入新员工", {i["label"] for i in admin_sugg.json()["data"]})
        self.assertNotIn("批量导入新员工", {i["label"] for i in normal_sugg.json()["data"]})

    def test_02_conversation_crud_and_ownership_isolation(self) -> None:
        created = self.client.post(
            "/api/v1/agent/conversations",
            json={"title": "管理员专属会话"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(created.status_code, 200)
        conv_id = created.json()["data"]["id"]

        # 跨用户读取/修改/删除均 403
        msg_cross = self.client.get(
            f"/api/v1/agent/conversations/{conv_id}/messages", headers={"token": self.normal_token}
        )
        self.assertEqual(msg_cross.status_code, 403)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/agent/conversations/{conv_id}",
                json={"title": "篡改"},
                headers={"token": self.normal_token},
            ).status_code,
            403,
        )
        del_cross = self.client.delete(f"/api/v1/agent/conversations/{conv_id}", headers={"token": self.normal_token})
        self.assertEqual(del_cross.status_code, 403)

        # 本人可更新与软删除
        self.assertEqual(
            self.client.patch(
                f"/api/v1/agent/conversations/{conv_id}",
                json={"title": "重命名会话"},
                headers={"token": self.admin_token},
            ).status_code,
            200,
        )
        del_self = self.client.delete(f"/api/v1/agent/conversations/{conv_id}", headers={"token": self.admin_token})
        self.assertEqual(del_self.status_code, 200)

    def test_03_xlsx_upload_preview_confirm_import_and_export(self) -> None:
        # 1. 上传中文/乱序表头 Excel
        xlsx_bytes = _build_xlsx_bytes(
            ["电子邮箱", "姓名", "初始密码", "部门", "用户名"],
            [["p3_imp@example.com", "导入测试员", "ImportPass!2026", "P3测试财务部", "p3_imported"]],
        )
        xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        upload_resp = self.client.post(
            "/api/v1/agent/attachments/upload",
            files={"file": ("roster.xlsx", xlsx_bytes, xlsx_mime)},
            headers={"token": self.admin_token},
        )
        self.assertEqual(upload_resp.status_code, 200, upload_resp.text)
        file_id = upload_resp.json()["data"]["file_id"]

        # 2. 通过 scripted orchestrator 走完 normalize_and_preview -> confirm_users_import_csv 审批挂起
        script_preview = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_prev",
                        tool_name="normalize_and_preview_users_import",
                        tool_arguments={"file_id": file_id},
                    ),
                    LLMStreamChunk(kind="usage", prompt_tokens=100, completion_tokens=30),
                ],
                [
                    LLMStreamChunk(kind="text_delta", text="已完成解析预览。"),
                    LLMStreamChunk(kind="usage", prompt_tokens=120, completion_tokens=20),
                ],
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_preview)):
            resp = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "帮我导入这份花名册", "attachment_file_ids": [file_id]},
                headers={"token": self.admin_token, "X-Request-ID": "trace-p3-import-preview"},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        events = _parse_sse_events(resp.text)
        event_names = [e[0] for e in events]
        self.assertIn("session", event_names)
        self.assertIn("tool_start", event_names)
        self.assertIn("tool_result", event_names)
        self.assertIn("done", event_names)

        preview_evt = next(
            p for name, p in events if name == "tool_result" and p["name"] == "normalize_and_preview_users_import"
        )
        norm_file_id = preview_evt["artifact"]["data"]["normalized_file_id"]
        self.assertEqual(preview_evt["artifact"]["data"]["valid_count"], 1)
        self.assertEqual(preview_evt["artifact"]["data"]["preview_rows"][0]["password"], "******")

        # 3. 发起 confirm_users_import_csv 挂起审批单
        script_confirm = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_imp",
                        tool_name="confirm_users_import_csv",
                        tool_arguments={"normalized_file_id": norm_file_id},
                    ),
                ]
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_confirm)):
            resp2 = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "确认导入", "execution_mode": "confirm_write"},
                headers={"token": self.admin_token, "X-Request-ID": "trace-p3-import-exec"},
            )
        events2 = _parse_sse_events(resp2.text)
        appr_evt = next(p for name, p in events2 if name == "approval_required")
        approval_uid = appr_evt["approval_uid"]

        # 跨用户 confirm 必须 403
        cross = self.client.post(
            f"/api/v1/agent/approvals/{approval_uid}/confirm",
            json={"decision": "approve"},
            headers={"token": self.normal_token},
        )
        self.assertEqual(cross.status_code, 403)

        # 传入篡改字段 edited_payload 必须 422
        tamper = self.client.post(
            f"/api/v1/agent/approvals/{approval_uid}/confirm",
            json={"decision": "approve", "edited_payload": {"x": 1}},
            headers={"token": self.admin_token},
        )
        self.assertEqual(tamper.status_code, 422)

        # 本人确认执行 -> 落库真实用户并写入 [AI助手] OperateLog
        confirm_ok = self.client.post(
            f"/api/v1/agent/approvals/{approval_uid}/confirm",
            json={"decision": "approve"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(confirm_ok.status_code, 200, confirm_ok.text)
        self.assertTrue(confirm_ok.json()["data"]["ok"])
        self.assertIn("user", confirm_ok.json()["data"]["domain_mutated"])

        async def _verify_imported_and_log() -> None:
            async with database.AsyncSessionLocal() as session:
                u = await session.scalar(select(User).where(User.username == "p3_imported").limit(1))
                self.assertIsNotNone(u)
                log_row = await session.scalar(
                    select(OperateLog).where(OperateLog.trace_id == "trace-p3-import-exec").limit(1)
                )
                self.assertIsNotNone(log_row)
                self.assertTrue(log_row.action.startswith("[AI助手]"))
                self.assertEqual((log_row.extra or {})["ai_agent"]["approval_uid"], approval_uid)

        asyncio.run(_verify_imported_and_log())

        # 4. 导出 CSV 环回与下载 token 归属校验
        script_export = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_exp",
                        tool_name="export_users_csv",
                        tool_arguments={"username": "p3_imported"},
                    ),
                ],
                [LLMStreamChunk(kind="text_delta", text="已生成导出下载卡片")],
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_export)):
            exp_resp = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "导出导入测试员"},
                headers={"token": self.admin_token},
            )
        exp_events = _parse_sse_events(exp_resp.text)
        exp_evt = next(p for name, p in exp_events if name == "tool_result" and p["name"] == "export_users_csv")
        dl_url = exp_evt["artifact"]["data"]["download_url"]

        # 跨用户下载 -> 403
        self.assertEqual(self.client.get(dl_url, headers={"token": self.normal_token}).status_code, 403)
        # 本人下载 -> 200 CSV
        dl_ok = self.client.get(dl_url, headers={"token": self.admin_token})
        self.assertEqual(dl_ok.status_code, 200)
        self.assertIn("p3_imported", dl_ok.content.decode("utf-8-sig"))

    def test_04_destructive_force_approval_and_ephemeral_secret_not_persisted(self) -> None:
        # auto_write 模式下 reset_user_password 仍强制弹出审批卡
        script_reset = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_pwd",
                        tool_name="reset_user_password",
                        tool_arguments={"user_id": self.normal_user_id},
                    ),
                ]
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_reset)):
            resp = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "帮我重置 p3_normal 的密码", "execution_mode": "auto_write"},
                headers={"token": self.admin_token, "X-Request-ID": "trace-p3-reset"},
            )
        events = _parse_sse_events(resp.text)
        appr_evt = next(p for name, p in events if name == "approval_required")
        self.assertEqual(appr_evt["risk_level"], "destructive")
        approval_uid = appr_evt["approval_uid"]

        confirm_resp = self.client.post(
            f"/api/v1/agent/approvals/{approval_uid}/confirm",
            json={"decision": "approve"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(confirm_resp.status_code, 200, confirm_resp.text)
        data = confirm_resp.json()["data"]
        self.assertIsNotNone(data["ephemeral_secret"])
        plaintext_pwd = data["ephemeral_secret"]["value"]
        self.assertTrue(len(plaintext_pwd) >= 8)

        # 验证数据库 ai_message 与 ai_action_approval.result_snapshot 均无明文密码
        async def _check_no_plaintext() -> None:
            async with database.AsyncSessionLocal() as session:
                appr = await session.scalar(
                    select(AIActionApproval).where(AIActionApproval.approval_uid == approval_uid).limit(1)
                )
                assert appr is not None
                self.assertNotIn(plaintext_pwd, json.dumps(appr.result_snapshot, ensure_ascii=False))
                msgs = list(
                    (
                        await session.scalars(
                            select(AIMessage).where(AIMessage.conversation_id == appr.conversation_id)
                        )
                    ).all()
                )
                for msg in msgs:
                    self.assertNotIn(plaintext_pwd, msg.content)
                    self.assertNotIn(plaintext_pwd, json.dumps(msg.artifacts or [], ensure_ascii=False))

        asyncio.run(_check_no_plaintext())

        # 恢复 p3_normal 密码供后续限流测试登录使用
        self.client.post(
            "/api/v1/user/reset_password",
            json={"user_id": self.normal_user_id, "new_password": "P3NormalPass!2026"},
            headers={"token": self.admin_token},
        )
        self.__class__.normal_token = self._login("p3_normal", "P3NormalPass!2026")

    def test_05_rate_limits_429(self) -> None:
        rate_limiter.reset()

        async def _set_limits(per_min: str, daily: str) -> None:
            async with database.AsyncSessionLocal() as session:
                row_min = await session.scalar(
                    select(SysConfig).where(SysConfig.config_key == "ai.rate_limit_per_minute")
                )
                row_day = await session.scalar(select(SysConfig).where(SysConfig.config_key == "ai.daily_turn_limit"))
                assert row_min is not None and row_day is not None
                row_min.value = per_min
                row_day.value = daily
                await session.commit()
            config_controller.invalidate_cache()

        asyncio.run(_set_limits("1", "100"))
        script_ok = _ScriptedLLMClient([[LLMStreamChunk(kind="text_delta", text="ok")]])
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_ok)):
            r1 = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "查一下用户列表"},
                headers={"token": self.normal_token},
            )
            self.assertEqual(r1.status_code, 200)
            r2 = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "再查一下"},
                headers={"token": self.normal_token},
            )
            self.assertEqual(r2.status_code, 429)

        # 验证每日轮次上限 429
        rate_limiter.reset()
        asyncio.run(_set_limits("20", "1"))
        r3 = self.client.post(
            "/api/v1/agent/chat/stream",
            json={"message": "超过每日轮次"},
            headers={"token": self.normal_token},
        )
        self.assertEqual(r3.status_code, 429)

        # 复位参数
        asyncio.run(_set_limits("20", "100"))
        self.client.portal.call(flush_pending_audit_logs)

    def test_orchestrator_preserves_gemini_extra_content_roundtrip(self) -> None:
        gemini_sig = {"google": {"thought_signature": "sig-roundtrip-check"}}
        script = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_sig_1",
                        tool_name="discover_admin_apis",
                        tool_arguments={"keyword": "log"},
                        tool_extra_content=gemini_sig,
                    ),
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_plain_2",
                        tool_name="discover_admin_apis",
                        tool_arguments={"keyword": "dept"},
                    ),
                    LLMStreamChunk(kind="usage", prompt_tokens=100, completion_tokens=20),
                ],
                [
                    LLMStreamChunk(kind="text_delta", text="已发现相关接口。"),
                    LLMStreamChunk(kind="usage", prompt_tokens=120, completion_tokens=15),
                ],
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script)):
            resp = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "帮我查看日志和部门接口"},
                headers={"token": self.admin_token, "X-Request-ID": "trace-p3-gemini-sig"},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        events = _parse_sse_events(resp.text)
        self.assertIn("done", [e[0] for e in events])
        replayed_messages = script.received_messages[-1]
        assistant_tool_msg = next(m for m in replayed_messages if m.get("role") == "assistant" and m.get("tool_calls"))
        replayed_tcs = assistant_tool_msg["tool_calls"]
        self.assertEqual(len(replayed_tcs), 2)
        self.assertEqual(replayed_tcs[0].get("extra_content"), gemini_sig)
        self.assertNotIn("extra_content", replayed_tcs[1])
        self.client.portal.call(flush_pending_audit_logs)

    def test_human_friendly_approval_trimming_lifecycle_logs_and_ref_code_search(self) -> None:
        from datetime import datetime, timedelta, timezone

        from app.models.agent import AIConversation

        # 1. 超管发起 create_user（含真实部门/角色/性别/密码/状态），验证中文 display_items 与技术字段完整保留
        async def _prepare_refs() -> tuple[int, int, int, int]:
            async with database.AsyncSessionLocal() as session:
                dept = await session.scalar(select(Dept).where(Dept.deleted_at.is_(None)).limit(1))
                role = await session.scalar(select(Role).where(Role.deleted_at.is_(None)).limit(1))
                normal = await session.scalar(select(User).where(User.username == "p3_normal"))
                assert dept is not None and role is not None and normal is not None
                # 授予普通用户创建用户与查看历史权限，用于验证非超管服务端裁剪
                api_create = await session.scalar(
                    select(Api).where(Api.method == "POST", Api.path == "/api/v1/user/create")
                )
                assert api_create is not None
                normal_role = await session.scalar(select(Role).where(Role.name == "P3普通只读"))
                assert normal_role is not None
                await session.refresh(normal_role, attribute_names=["apis"])
                if api_create not in normal_role.apis:
                    normal_role.apis.append(api_create)
                    await session.commit()
                    invalidate_permission_cache()
                return int(dept.id), int(role.id), int(normal.id), int(normal_role.id)

        dept_id, role_id, normal_id, _ = asyncio.run(_prepare_refs())

        trace_admin = "adaa6512ffff00001111222233334444"
        script_admin = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_cu_admin",
                        tool_name="create_user",
                        tool_arguments={
                            "username": "friendly_u1",
                            "email": "friendly_u1@example.com",
                            "password": "PlainPassword!99",
                            "sex": 1,
                            "status": 0,
                            "dept_id": dept_id,
                            "role_ids": [role_id],
                        },
                    ),
                    LLMStreamChunk(kind="usage", prompt_tokens=80, completion_tokens=20),
                ]
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_admin)):
            r_admin = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "帮我创建用户 friendly_u1"},
                headers={"token": self.admin_token, "X-Request-ID": trace_admin},
            )
        self.assertEqual(r_admin.status_code, 200, r_admin.text)
        events_admin = _parse_sse_events(r_admin.text)
        appr_evt_admin = next(p for name, p in events_admin if name == "approval_required")
        self.assertEqual(appr_evt_admin["method"], "POST")
        self.assertEqual(appr_evt_admin["path"], "/api/v1/user/create")
        self.assertEqual(appr_evt_admin["trace_id"], trace_admin)
        self.assertEqual(appr_evt_admin["error_ref_code"], "")
        items_map = {item["label"]: item["value"] for item in appr_evt_admin["display_items"]}
        self.assertEqual(items_map["登录账号"], "friendly_u1")
        self.assertEqual(items_map["电子邮箱"], "friendly_u1@example.com")
        self.assertEqual(items_map["性别"], "男")
        self.assertEqual(items_map["账号状态"], "启用")
        self.assertEqual(items_map["登录密码"], "已设置（安全隐藏）")
        self.assertNotIn("PlainPassword!99", str(appr_evt_admin["display_items"]))
        self.assertNotIn("ID=", items_map["所属部门"])
        self.assertNotIn("ID=", items_map["分配角色"])

        # 2. 拒绝审批必须写入 operate_log（含完整 trace_id）且支持 8 位短参考编号检索
        reject_resp = self.client.post(
            f"/api/v1/agent/approvals/{appr_evt_admin['approval_uid']}/confirm",
            json={"decision": "reject", "reason": "信息需要再核对"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(reject_resp.status_code, 200, reject_resp.text)
        self.assertEqual(reject_resp.json()["data"]["error_ref_code"], "")

        short_search = self.client.get(
            "/api/v1/operatelog/list",
            params={"trace_id": trace_admin[:8], "type": "ai_approval"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(short_search.status_code, 200, short_search.text)
        self.assertGreaterEqual(short_search.json()["total"], 1)
        log_row = short_search.json()["data"][0]
        self.assertIn("[AI助手]", log_row["action"])
        self.assertIn("已拒绝", log_row["action"])
        self.assertEqual(log_row["trace_id"], trace_admin)
        self.assertNotIn("PlainPassword!99", str(log_row.get("extra") or {}))

        # 3. 普通用户发起审批：SSE 与历史消息响应必须彻底裁剪技术字段，且仅在失败时返回 8 位 error_ref_code
        trace_normal = "bbcc7788aaaa00001111222233334444"
        script_normal = _ScriptedLLMClient(
            [
                [
                    LLMStreamChunk(
                        kind="tool_call_complete",
                        tool_call_id="tc_cu_norm",
                        tool_name="create_user",
                        tool_arguments={
                            "username": "admin",  # 故意重名触发失败
                            "email": "dup@example.com",
                            "password": "DupPassword!99",
                            "sex": 2,
                            "status": 0,
                        },
                    ),
                    LLMStreamChunk(kind="usage", prompt_tokens=60, completion_tokens=15),
                ]
            ]
        )
        with patch("app.api.v1.agent.chat.agent_orchestrator", AgentOrchestrator(llm_client=script_normal)):
            r_norm = self.client.post(
                "/api/v1/agent/chat/stream",
                json={"message": "帮我创建用户 admin"},
                headers={"token": self.normal_token, "X-Request-ID": trace_normal},
            )
        self.assertEqual(r_norm.status_code, 200, r_norm.text)
        events_norm = _parse_sse_events(r_norm.text)
        conv_id = next(p["conversation_id"] for name, p in events_norm if name == "session")
        appr_evt_norm = next(p for name, p in events_norm if name == "approval_required")
        done_evt_norm = next(p for name, p in events_norm if name == "done")

        self.assertEqual(appr_evt_norm["tool_name"], "")
        self.assertEqual(appr_evt_norm["method"], "")
        self.assertEqual(appr_evt_norm["path"], "")
        self.assertIsNone(appr_evt_norm["params"])
        self.assertIsNone(appr_evt_norm["body"])
        self.assertEqual(appr_evt_norm["trace_id"], "")
        self.assertEqual(done_evt_norm["trace_id"], "")
        self.assertTrue(len(appr_evt_norm["display_items"]) >= 4)

        # 普通用户确认重名创建 → 失败返回 8 位 error_ref_code 且写 operate_log
        fail_confirm = self.client.post(
            f"/api/v1/agent/approvals/{appr_evt_norm['approval_uid']}/confirm",
            json={"decision": "approve"},
            headers={"token": self.normal_token},
        )
        self.assertEqual(fail_confirm.status_code, 200, fail_confirm.text)
        fail_data = fail_confirm.json()["data"]
        self.assertEqual(fail_data["status"], "failed")
        self.assertEqual(fail_data["trace_id"], "")
        self.assertIsNone(fail_data["result_snapshot"])
        self.assertEqual(fail_data["error_ref_code"], trace_normal[:8])

        # 管理员搜 8 位短码可查到失败日志
        fail_search = self.client.get(
            "/api/v1/operatelog/list",
            params={"trace_id": trace_normal[:8], "type": "ai_approval"},
            headers={"token": self.admin_token},
        )
        self.assertEqual(fail_search.status_code, 200)
        self.assertGreaterEqual(fail_search.json()["total"], 1)
        self.assertFalse(fail_search.json()["data"][0]["success"])

        # 普通用户拉取历史消息：严格无 trace_id / model_code / 英文 tool_name
        hist_resp = self.client.get(
            f"/api/v1/agent/conversations/{conv_id}/messages",
            headers={"token": self.normal_token},
        )
        self.assertEqual(hist_resp.status_code, 200)
        assistant_hist = next(m for m in hist_resp.json()["data"] if m["role"] == "assistant")
        self.assertEqual(assistant_hist["trace_id"], "")
        self.assertEqual(assistant_hist["model_code"], "")
        for step in assistant_hist["tool_calls"] or []:
            self.assertEqual(step["name"], "")
        hist_appr = assistant_hist["approvals"][0]
        self.assertEqual(hist_appr["method"], "")
        self.assertEqual(hist_appr["path"], "")
        self.assertEqual(hist_appr["trace_id"], "")
        self.assertEqual(hist_appr["error_ref_code"], trace_normal[:8])

        # 4. 过期审批与权限变更 403 均写入 operate_log
        async def _seed_expired_and_forbidden() -> tuple[str, str]:
            async with database.AsyncSessionLocal() as session:
                conv = await session.scalar(select(AIConversation).where(AIConversation.user_id == normal_id).limit(1))
                msg = await session.scalar(select(AIMessage).where(AIMessage.conversation_id == conv.id).limit(1))
                assert conv is not None and msg is not None
                exp_appr = AIActionApproval(
                    approval_uid="test-expired-lifecycle-uid",
                    conversation_id=conv.id,
                    message_id=msg.id,
                    user_id=normal_id,
                    tool_name="create_user",
                    risk_level="write",
                    title="过期测试单",
                    http_method="POST",
                    http_path="/api/v1/user/create",
                    request_body={"username": "exp_u"},
                    status="pending",
                    trace_id="exp12345abcdef",
                    expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
                )
                forb_appr = AIActionApproval(
                    approval_uid="test-forbidden-lifecycle-uid",
                    conversation_id=conv.id,
                    message_id=msg.id,
                    user_id=normal_id,
                    tool_name="delete_user",
                    risk_level="destructive",
                    title="越权测试单",
                    http_method="DELETE",
                    http_path="/api/v1/user/delete",
                    request_params={"user_id": 1},
                    status="pending",
                    trace_id="frb12345abcdef",
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
                )
                session.add_all([exp_appr, forb_appr])
                await session.commit()
                return exp_appr.approval_uid, forb_appr.approval_uid

        exp_uid, forb_uid = asyncio.run(_seed_expired_and_forbidden())
        r_exp = self.client.post(
            f"/api/v1/agent/approvals/{exp_uid}/confirm",
            json={"decision": "approve"},
            headers={"token": self.normal_token},
        )
        self.assertEqual(r_exp.status_code, 410)
        r_forb = self.client.post(
            f"/api/v1/agent/approvals/{forb_uid}/confirm",
            json={"decision": "approve"},
            headers={"token": self.normal_token},
        )
        self.assertEqual(r_forb.status_code, 403)
        self.assertNotIn("/api/v1/user/delete", r_forb.text)

        exp_log = self.client.get(
            "/api/v1/operatelog/list",
            params={"trace_id": "exp12345"},
            headers={"token": self.admin_token},
        )
        forb_log = self.client.get(
            "/api/v1/operatelog/list",
            params={"trace_id": "frb12345"},
            headers={"token": self.admin_token},
        )
        self.assertGreaterEqual(exp_log.json()["total"], 1)
        self.assertGreaterEqual(forb_log.json()["total"], 1)
        # 普通用户重新拉取历史消息，403 审批单的 error_message 也不得泄露 /api/v1/ 路径
        hist_after_forb = self.client.get(
            f"/api/v1/agent/conversations/{conv_id}/messages",
            headers={"token": self.normal_token},
        )
        self.assertEqual(hist_after_forb.status_code, 200)
        self.assertNotIn("/api/v1/user/delete", hist_after_forb.text)
        self.client.portal.call(flush_pending_audit_logs)
