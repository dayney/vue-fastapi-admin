import base64
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.api.v1.base import base_router
from app.api.v1.base.security import router as base_security_router
from app.api.v1.depts import depts_router
from app.api.v1.errorlog import errorlog_router
from app.api.v1.loginlog import loginlog_router
from app.api.v1.monitor import health_router, monitor_router
from app.api.v1.online import online_router
from app.api.v1.operatelog import operatelog_router
from app.api.v1.users import users_router
from app.controllers.session import (
    check_login_lock,
    check_maintenance_mode,
    clear_login_failures,
    create_user_session,
    get_security_config,
    record_login_failure,
    record_login_log,
    validate_password_policy,
    verify_secondary_password,
)
from app.core import database
from app.core.captcha import create_captcha, verify_captcha
from app.core.ctx import CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT, CTX_USER_ID
from app.core.exceptions import NotFoundError, flush_pending_error_logs, register_exception_handlers
from app.core.init_app import make_middlewares
from app.core.middlewares import flush_pending_audit_logs
from app.core.operate_log import compute_field_diff, record_operate_log
from app.core.rate_limit import rate_limit, rate_limiter
from app.models.admin import Dept, Role, User
from app.models.config import SysConfig
from app.models.enums import (
    BackupStatus,
    CommonStatus,
    ErrorProcessStatus,
    LoginResult,
    LoginType,
    NoticeType,
    OperateType,
)
from app.models.job import DbBackup
from app.models.log import ErrorLog, LoginLog, OperateLog
from app.models.notice import NotifyMessage
from app.models.security import LoginAttempt, LoginCaptcha, PasswordHistory, UserSession
from app.schemas.base import Success
from app.settings.config import settings
from app.utils.jwt_utils import issue_user_token
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


def _build_test_app() -> FastAPI:
    """构建集成测试用 FastAPI 应用（不修改共享 app/__init__.py 与 app/api/v1/__init__.py）。"""
    from app.core.dependency import DependPermission

    test_app = FastAPI(title="Security & Log Test App", middleware=make_middlewares())
    register_exception_handlers(test_app)

    test_router = APIRouter()

    @test_router.get("/boom", summary="触发未捕获异常")
    async def trigger_boom():
        raise RuntimeError("simulated unhandled error for ErrorLog test")

    @test_router.get("/limited", summary="限流测试接口", dependencies=[rate_limit("test_scope", 3, 60)])
    async def limited_endpoint():
        return Success(data={"ok": True})

    @test_router.post(
        "/sensitive",
        summary="二次密码确认测试接口",
        dependencies=[Depends(verify_secondary_password)],
    )
    async def sensitive_endpoint():
        return Success(data={"confirmed": True})

    v1_router = APIRouter()
    v1_router.include_router(base_router, prefix="/base")
    v1_router.include_router(base_security_router, prefix="/base", tags=["基础模块"])
    v1_router.include_router(users_router, prefix="/user", dependencies=[DependPermission])
    v1_router.include_router(depts_router, prefix="/dept", dependencies=[DependPermission])
    v1_router.include_router(online_router, prefix="/online", dependencies=[DependPermission])
    v1_router.include_router(loginlog_router, prefix="/loginlog", dependencies=[DependPermission])
    v1_router.include_router(operatelog_router, prefix="/operatelog", dependencies=[DependPermission])
    v1_router.include_router(errorlog_router, prefix="/errorlog", dependencies=[DependPermission])
    v1_router.include_router(monitor_router, prefix="/monitor", dependencies=[DependPermission])
    v1_router.include_router(test_router, prefix="/test", tags=["测试辅助"])

    test_app.include_router(health_router)
    test_app.include_router(v1_router, prefix="/api/v1")
    return test_app


class TestSecurityLogAndMonitor(unittest.TestCase):
    """覆盖验证码、限流、密码策略、登录锁定、在线会话、三类日志与系统监控全链路测试。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        rate_limiter.reset()
        cls.app = _build_test_app()
        cls._client_cm = TestClient(cls.app, raise_server_exceptions=False)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login(cls.client, "admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}

    @classmethod
    def tearDownClass(cls):
        cls.client.portal.call(flush_pending_audit_logs)
        cls.client.portal.call(flush_pending_error_logs)
        cls._client_cm.__exit__(None, None, None)
        rate_limiter.reset()

    @staticmethod
    def _login(client: TestClient, username: str, password: str) -> str:
        resp = client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    async def _set_config(self, config_key: str, value: str) -> str:
        async with database.AsyncSessionLocal() as session:
            cfg = await session.scalar(select(SysConfig).where(SysConfig.config_key == config_key))
            assert cfg is not None, f"missing config: {config_key}"
            old_val = cfg.value
            cfg.value = value
            await session.commit()
            return old_val

    async def _issue_session_tokens(
        self,
        user_id: int,
        ip: str = "10.0.0.10",
        user_agent: str = "pytest-agent/1.0",
    ) -> tuple[str, str, str]:
        async with database.AsyncSessionLocal() as session:
            user = await session.scalar(select(User).where(User.id == user_id))
            assert user is not None
            session_id = secrets.token_hex(16)
            access_token = issue_user_token(user=user, token_type="access", session_id=session_id)
            refresh_token = issue_user_token(user=user, token_type="refresh", session_id=session_id)
            await create_user_session(
                session,
                user=user,
                session_id=session_id,
                refresh_token=refresh_token,
                ip=ip,
                user_agent=user_agent,
            )
            await record_login_log(
                session,
                log_type=LoginType.LOGIN,
                user_id=user.id,
                username=user.username,
                result=LoginResult.SUCCESS,
                user_ip=ip,
                user_agent=user_agent,
            )
            await session.commit()
            return session_id, access_token, refresh_token

    def _create_user_via_api(
        self,
        *,
        username: str,
        email: str,
        password: str = "UserPass!123",
        dept_id: int | None = None,
        role_ids: list[int] | None = None,
    ) -> int:
        resp = self.client.post(
            "/api/v1/user/create",
            json={
                "username": username,
                "email": email,
                "password": password,
                "status": CommonStatus.NORMAL.value,
                "is_superuser": False,
                "dept_id": dept_id,
                "role_ids": role_ids or [],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _get_id() -> int:
            async with database.AsyncSessionLocal() as session:
                uid = await session.scalar(select(User.id).where(User.username == username, User.deleted_at.is_(None)))
                assert uid is not None
                return int(uid)

        return self.client.portal.call(_get_id)

    def test_01_captcha_lifecycle_and_fail_fast(self):
        # 1) 默认关闭验证码
        resp_disabled = self.client.get("/api/v1/base/captcha")
        self.assertEqual(resp_disabled.status_code, 200, resp_disabled.text)
        self.assertEqual(resp_disabled.json()["data"], {"enabled": False, "captcha_id": "", "svg": ""})

        # 2) 开启验证码后生成有效 SVG Data URI
        old_val = self.client.portal.call(self._set_config, "security.captcha_enabled", "true")
        try:
            resp_enabled = self.client.get("/api/v1/base/captcha")
            self.assertEqual(resp_enabled.status_code, 200, resp_enabled.text)
            data = resp_enabled.json()["data"]
            self.assertTrue(data["enabled"])
            self.assertTrue(data["captcha_id"])
            self.assertTrue(data["svg"].startswith("data:image/svg+xml;base64,"))
            svg_raw = base64.b64decode(data["svg"].split(",", 1)[1]).decode("utf-8")
            self.assertIn("<svg", svg_raw)

            async def _fetch_code(cid: str) -> str:
                async with database.AsyncSessionLocal() as session:
                    rec = await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == cid))
                    assert rec is not None
                    return rec.code

            code = self.client.portal.call(_fetch_code, data["captcha_id"])
            self.assertEqual(len(code), 4)

            # 3) 大小写不敏感一次性消费成功，再次使用被拒
            async def _verify_once() -> None:
                async with database.AsyncSessionLocal() as session:
                    await verify_captcha(session, data["captcha_id"], code.lower())
                    await session.commit()

                async with database.AsyncSessionLocal() as session:
                    with self.assertRaises(Exception) as ctx:
                        await verify_captcha(session, data["captcha_id"], code)
                    self.assertEqual(getattr(ctx.exception, "status_code", None), 400)

            self.client.portal.call(_verify_once)

            # 4) 错误验证码与过期验证码均抛出 400 并消费掉
            async def _verify_errors() -> None:
                async with database.AsyncSessionLocal() as session:
                    cid_wrong, _ = await create_captcha(session)
                    await session.commit()

                async with database.AsyncSessionLocal() as session:
                    with self.assertRaises(Exception) as ctx_wrong:
                        await verify_captcha(session, cid_wrong, "ZZZZ")
                    self.assertEqual(getattr(ctx_wrong.exception, "status_code", None), 400)
                    await session.commit()

                async with database.AsyncSessionLocal() as session:
                    rec = await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == cid_wrong))
                    assert rec is not None and rec.used is True

                async with database.AsyncSessionLocal() as session:
                    cid_exp, _ = await create_captcha(session, ttl_seconds=-10)
                    await session.commit()

                async with database.AsyncSessionLocal() as session:
                    with self.assertRaises(Exception) as ctx_exp:
                        await verify_captcha(session, cid_exp, "ABCD")
                    self.assertEqual(getattr(ctx_exp.exception, "status_code", None), 400)

                async with database.AsyncSessionLocal() as session:
                    with self.assertRaises(Exception) as ctx_empty:
                        await verify_captcha(session, "", "")
                    self.assertEqual(getattr(ctx_empty.exception, "status_code", None), 400)

            self.client.portal.call(_verify_errors)
        finally:
            self.client.portal.call(self._set_config, "security.captcha_enabled", old_val)

    def test_02_rate_limiter_dependency(self):
        rate_limiter.reset("test_scope")
        for idx in range(3):
            r = self.client.get("/api/v1/test/limited")
            self.assertEqual(r.status_code, 200, f"request #{idx + 1}: {r.text}")

        blocked = self.client.get("/api/v1/test/limited")
        self.assertEqual(blocked.status_code, 429, blocked.text)
        with self.assertRaises(Exception) as ctx:
            rate_limiter.check("test_scope", "test-client", 1, 60)
            rate_limiter.check("test_scope", "test-client", 1, 60)
        self.assertEqual(getattr(ctx.exception, "status_code", None), 429)
        self.assertIn("Retry-After", getattr(ctx.exception, "headers", {}))

        rate_limiter.reset("test_scope")
        recovered = self.client.get("/api/v1/test/limited")
        self.assertEqual(recovered.status_code, 200, recovered.text)

    def test_03_password_policy_and_force_change_password(self):
        uid = self._create_user_via_api(
            username="pwd_policy_user",
            email="pwd_policy@example.com",
            password="InitPassword!1",
        )
        sid_keep, token_keep, _ = self.client.portal.call(self._issue_session_tokens, uid, "10.0.1.1")
        sid_other, token_other, _ = self.client.portal.call(self._issue_session_tokens, uid, "10.0.1.2")

        # 1) 缺失配置 Fail-Fast 抛 NotFoundError
        async def _verify_missing_config() -> None:
            async with database.AsyncSessionLocal() as session:
                with self.assertRaises(NotFoundError):
                    await get_security_config(session, "security.not_exists_key")

        self.client.portal.call(_verify_missing_config)

        # 2) 长度不足 / 复杂度不够被拒
        for weak_pwd in ("Ab1!", "abcdefghij", "Abcdefghij", "Abcdefg123"):
            r_weak = self.client.post(
                "/api/v1/base/force_change_password",
                json={"old_password": "InitPassword!1", "new_password": weak_pwd},
                headers={"token": token_keep},
            )
            self.assertEqual(r_weak.status_code, 400, f"weak={weak_pwd}: {r_weak.text}")

        # 3) 历史密码不可复用校验（history_count = 3）
        async def _verify_history() -> None:
            async with database.AsyncSessionLocal() as session:
                user = await session.scalar(select(User).where(User.id == uid))
                assert user is not None
                for candidate in ("HistoryPass!1", "HistoryPass!2", "HistoryPass!3"):
                    await validate_password_policy(session, user, candidate, record_history=True)
                await session.commit()

                # 最近 3 次内复用直接报错
                with self.assertRaises(Exception) as ctx_dup:
                    await validate_password_policy(session, user, "HistoryPass!2", record_history=True)
                self.assertEqual(getattr(ctx_dup.exception, "status_code", None), 400)

        self.client.portal.call(_verify_history)

        # 4) 通过接口强制改密：校验成功、token_version 递增、其他端会话失效、记录 OperateLog
        r_ok = self.client.post(
            "/api/v1/base/force_change_password",
            json={"old_password": "InitPassword!1", "new_password": "BrandNewPass!99"},
            headers={"token": token_keep},
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.text)

        # 其他端会话已被吊销（401）
        r_other = self.client.get("/api/v1/base/my_sessions", headers={"token": token_other})
        self.assertEqual(r_other.status_code, 401, r_other.text)

        # 新密码可正常登录
        fresh_token = self._login(self.client, "pwd_policy_user", "BrandNewPass!99")
        self.assertTrue(fresh_token)

        async def _check_state() -> tuple[bool, int, Any]:
            async with database.AsyncSessionLocal() as session:
                user = await session.scalar(select(User).where(User.id == uid))
                assert user is not None
                other_sess = await session.scalar(select(UserSession).where(UserSession.session_id == sid_other))
                assert other_sess is not None
                keep_sess = await session.scalar(select(UserSession).where(UserSession.session_id == sid_keep))
                assert keep_sess is not None
                hist_count = len(
                    (await session.scalars(select(PasswordHistory).where(PasswordHistory.user_id == uid))).all()
                )
                return user.must_change_password, hist_count, (other_sess.revoked_at, keep_sess.revoked_at)

        must_change, hist_count, (other_revoked, keep_revoked) = self.client.portal.call(_check_state)
        self.assertFalse(must_change)
        self.assertGreaterEqual(hist_count, 4)
        self.assertIsNotNone(other_revoked)
        self.assertIsNone(keep_revoked)

    def test_04_login_lock_maintenance_and_secondary_password(self):
        uid = self._create_user_via_api(
            username="lock_test_user",
            email="lock_test@example.com",
            password="LockUser!123",
        )
        user_token = self._login(self.client, "lock_test_user", "LockUser!123")

        # 1) 登录失败次数达阈值后锁定，到期自动解除
        async def _verify_lock_flow() -> None:
            async with database.AsyncSessionLocal() as session:
                for _ in range(5):
                    await record_login_failure(session, "lock_test_user")
                await session.commit()

            async with database.AsyncSessionLocal() as session:
                with self.assertRaises(Exception) as ctx_locked:
                    await check_login_lock(session, "lock_test_user")
                self.assertEqual(getattr(ctx_locked.exception, "status_code", None), 423)

                # 模拟锁定期过期
                await session.execute(
                    update(LoginAttempt)
                    .where(LoginAttempt.username == "lock_test_user")
                    .values(locked_until=datetime.now(timezone.utc) - timedelta(minutes=1))
                )
                await session.commit()

            async with database.AsyncSessionLocal() as session:
                await check_login_lock(session, "lock_test_user")
                await clear_login_failures(session, "lock_test_user")
                await session.commit()

        self.client.portal.call(_verify_lock_flow)

        # 2) 维护模式拦截非超管、放行超管
        old_maint = self.client.portal.call(self._set_config, "site.maintenance_mode", "true")
        try:

            async def _verify_maint() -> None:
                async with database.AsyncSessionLocal() as session:
                    normal_u = await session.scalar(select(User).where(User.id == uid))
                    admin_u = await session.scalar(select(User).where(User.username == "admin"))
                    await check_maintenance_mode(session, admin_u)
                    with self.assertRaises(Exception) as ctx_maint:
                        await check_maintenance_mode(session, normal_u)
                    self.assertEqual(getattr(ctx_maint.exception, "status_code", None), 503)

            self.client.portal.call(_verify_maint)
        finally:
            self.client.portal.call(self._set_config, "site.maintenance_mode", old_maint)

        # 3) 二次密码确认依赖
        r_missing = self.client.post("/api/v1/test/sensitive", headers={"token": user_token})
        self.assertEqual(r_missing.status_code, 400, r_missing.text)

        r_wrong = self.client.post(
            "/api/v1/test/sensitive",
            json={"confirm_password": "WrongPassword!"},
            headers={"token": user_token},
        )
        self.assertEqual(r_wrong.status_code, 403, r_wrong.text)

        r_header_ok = self.client.post(
            "/api/v1/test/sensitive",
            headers={"token": user_token, "X-Confirm-Password": "LockUser!123"},
        )
        self.assertEqual(r_header_ok.status_code, 200, r_header_ok.text)

        r_body_ok = self.client.post(
            "/api/v1/test/sensitive",
            json={"confirm_password": "LockUser!123"},
            headers={"token": user_token},
        )
        self.assertEqual(r_body_ok.status_code, 200, r_body_ok.text)

    def test_05_sessions_online_kick_force_logout_and_single_session(self):
        # 创建部门和用户
        r_dept = self.client.post(
            "/api/v1/dept/create",
            json={"name": "安全审计部", "parent_id": 0, "sort": 1, "desc": ""},
            headers=self.admin_headers,
        )
        self.assertEqual(r_dept.status_code, 200, r_dept.text)

        async def _get_dept_and_admin() -> tuple[int, int]:
            async with database.AsyncSessionLocal() as session:
                dept_id = await session.scalar(select(Dept.id).where(Dept.name == "安全审计部"))
                admin_id = await session.scalar(select(User.id).where(User.username == "admin"))
                assert dept_id is not None and admin_id is not None
                return int(dept_id), int(admin_id)

        dept_id, admin_id = self.client.portal.call(_get_dept_and_admin)

        uid = self._create_user_via_api(
            username="session_user",
            email="session_user@example.com",
            password="SessionUser!1",
            dept_id=dept_id,
        )

        # 为 session_user 签发 2 个会话，为 admin 签发 1 个会话
        sid_u1, tok_u1, _ = self.client.portal.call(self._issue_session_tokens, uid, "192.168.10.1", "Chrome/120")
        sid_u2, tok_u2, _ = self.client.portal.call(self._issue_session_tokens, uid, "192.168.10.2", "Firefox/122")
        sid_adm, tok_adm, _ = self.client.portal.call(
            self._issue_session_tokens, admin_id, "192.168.10.99", "Safari/17"
        )

        # 1) /base/my_sessions 标记当前设备
        my_sess_resp = self.client.get("/api/v1/base/my_sessions", headers={"token": tok_u1})
        self.assertEqual(my_sess_resp.status_code, 200, my_sess_resp.text)
        my_sessions = my_sess_resp.json()["data"]
        by_sid = {item["session_id"]: item for item in my_sessions}
        self.assertTrue(by_sid[sid_u1]["is_current"])
        self.assertFalse(by_sid[sid_u2]["is_current"])

        # 2) /base/kick_my_session 不可踢当前设备，踢另一设备后该设备立刻 401
        kick_self = self.client.post(
            "/api/v1/base/kick_my_session",
            json={"session_id": sid_u1},
            headers={"token": tok_u1},
        )
        self.assertEqual(kick_self.status_code, 400, kick_self.text)

        kick_other = self.client.post(
            "/api/v1/base/kick_my_session",
            json={"session_id": sid_u2},
            headers={"token": tok_u1},
        )
        self.assertEqual(kick_other.status_code, 200, kick_other.text)

        r_kicked = self.client.get("/api/v1/base/my_sessions", headers={"token": tok_u2})
        self.assertEqual(r_kicked.status_code, 401, r_kicked.text)

        # 3) /online/list 联查用户名与部门，且支持过滤
        online_resp = self.client.get(
            "/api/v1/online/list",
            params={"page": 1, "page_size": 20, "username": "session_user"},
            headers={"token": tok_adm},
        )
        self.assertEqual(online_resp.status_code, 200, online_resp.text)
        online_items = online_resp.json()["data"]
        matched_u1 = next((item for item in online_items if item["session_id"] == sid_u1), None)
        self.assertIsNotNone(matched_u1)
        assert matched_u1 is not None
        self.assertEqual(matched_u1["dept_name"], "安全审计部")
        self.assertEqual(matched_u1["ip"], "192.168.10.1")

        # 4) /online/force_logout 不可强退自己，强退他人成功且写入 LoginLog + OperateLog
        force_self = self.client.post(
            "/api/v1/online/force_logout",
            json={"session_id": sid_adm},
            headers={"token": tok_adm},
        )
        self.assertEqual(force_self.status_code, 400, force_self.text)

        force_u1 = self.client.post(
            "/api/v1/online/force_logout",
            json={"session_id": sid_u1},
            headers={"token": tok_adm},
        )
        self.assertEqual(force_u1.status_code, 200, force_u1.text)
        self.assertEqual(self.client.get("/api/v1/base/my_sessions", headers={"token": tok_u1}).status_code, 401)

        # 5) /base/logout 吊销当前会话并记录 LoginLog(LOGOUT)
        logout_resp = self.client.post("/api/v1/base/logout", headers={"token": tok_adm})
        self.assertEqual(logout_resp.status_code, 200, logout_resp.text)
        self.assertEqual(self.client.get("/api/v1/base/my_sessions", headers={"token": tok_adm}).status_code, 401)

        # 6) 单端登录开关开启时创建新会话吊销旧会话
        old_single = self.client.portal.call(self._set_config, "security.single_session", "true")
        try:
            sid_a, tok_a, _ = self.client.portal.call(self._issue_session_tokens, uid, "10.10.1.1")
            sid_b, tok_b, _ = self.client.portal.call(self._issue_session_tokens, uid, "10.10.1.2")
            self.assertNotEqual(sid_a, sid_b)
            self.assertEqual(self.client.get("/api/v1/base/my_sessions", headers={"token": tok_a}).status_code, 401)
            self.assertEqual(self.client.get("/api/v1/base/my_sessions", headers={"token": tok_b}).status_code, 200)
        finally:
            self.client.portal.call(self._set_config, "security.single_session", old_single)

    def test_06_logs_crud_export_process_and_rbac_isolation(self):
        # 1) 写入业务操作日志与异常日志，测试过滤、详情、处理与导出
        async def _prepare_logs() -> tuple[int, str]:
            t1 = CTX_TRACE_ID.set("trace-op-log-001")
            t2 = CTX_CLIENT_IP.set("172.16.0.8")
            t3 = CTX_USER_AGENT.set("OpTestUA/2.0")
            try:
                async with database.AsyncSessionLocal() as session:
                    admin = await session.scalar(select(User).where(User.username == "admin"))
                    assert admin is not None
                    t4 = CTX_USER_ID.set(int(admin.id))
                    try:
                        diff = compute_field_diff(
                            {"name": "旧名称", "status": 0},
                            {"name": "新名称", "status": 1},
                        )
                        op = await record_operate_log(
                            session,
                            type="user",
                            sub_type=OperateType.UPDATE,
                            biz_id="1001",
                            action="更新用户状态",
                            extra=diff,
                        )
                        await session.commit()
                        return int(op.id), op.trace_id
                    finally:
                        CTX_USER_ID.reset(t4)
            finally:
                CTX_USER_AGENT.reset(t3)
                CTX_CLIENT_IP.reset(t2)
                CTX_TRACE_ID.reset(t1)

        op_id, op_trace_id = self.client.portal.call(_prepare_logs)
        self.assertEqual(op_trace_id, "trace-op-log-001")

        # 触发未捕获异常写入 ErrorLog
        boom_resp = self.client.get(
            "/api/v1/test/boom",
            headers={"X-Request-ID": "trace-boom-001"},
        )
        self.assertEqual(boom_resp.status_code, 500, boom_resp.text)
        self.assertEqual(boom_resp.json()["trace_id"], "trace-boom-001")
        self.client.portal.call(flush_pending_error_logs)

        # 登录日志查询、个人登录日志、导出与删除
        my_logs_resp = self.client.get("/api/v1/base/my_login_logs", headers=self.admin_headers)
        self.assertEqual(my_logs_resp.status_code, 200, my_logs_resp.text)

        login_list = self.client.get(
            "/api/v1/loginlog/list",
            params={"page": 1, "page_size": 10, "start_time": "", "end_time": ""},
            headers=self.admin_headers,
        )
        self.assertEqual(login_list.status_code, 200, login_list.text)
        self.assertGreaterEqual(login_list.json()["total"], 1)

        login_export = self.client.get("/api/v1/loginlog/export", headers=self.admin_headers)
        self.assertEqual(login_export.status_code, 200)
        self.assertTrue(login_export.content.startswith(b"\xef\xbb\xbf"))

        # 插入一条待删登录日志
        async def _insert_temp_login_log() -> int:
            async with database.AsyncSessionLocal() as session:
                rec = await record_login_log(
                    session,
                    log_type=LoginType.LOGIN,
                    username="to_delete_log",
                    result=LoginResult.BAD_CREDENTIALS,
                    fail_reason="bad pwd",
                )
                await session.commit()
                return int(rec.id)

        temp_login_id = self.client.portal.call(_insert_temp_login_log)
        del_login = self.client.delete(
            "/api/v1/loginlog/delete",
            params={"ids": [temp_login_id]},
            headers=self.admin_headers,
        )
        self.assertEqual(del_login.status_code, 200, del_login.text)
        self.assertEqual(del_login.json()["data"]["deleted_count"], 1)

        # 操作日志查询、详情（含 diff）、导出与删除
        op_list = self.client.get(
            "/api/v1/operatelog/list",
            params={"trace_id": "trace-op-log-001", "type": "user"},
            headers=self.admin_headers,
        )
        self.assertEqual(op_list.status_code, 200, op_list.text)
        self.assertEqual(op_list.json()["total"], 1)

        op_get = self.client.get(
            "/api/v1/operatelog/get",
            params={"id": op_id},
            headers=self.admin_headers,
        )
        self.assertEqual(op_get.status_code, 200, op_get.text)
        self.assertIn("name", op_get.json()["data"]["extra"]["changes"])

        op_export = self.client.get("/api/v1/operatelog/export", headers=self.admin_headers)
        self.assertEqual(op_export.status_code, 200)
        self.assertTrue(op_export.content.startswith(b"\xef\xbb\xbf"))

        op_del = self.client.delete(
            "/api/v1/operatelog/delete",
            params={"id": op_id},
            headers=self.admin_headers,
        )
        self.assertEqual(op_del.status_code, 200, op_del.text)

        # 异常日志列表、详情、处理与导出
        err_list = self.client.get(
            "/api/v1/errorlog/list",
            params={"trace_id": "trace-boom-001", "process_status": ErrorProcessStatus.UNPROCESSED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(err_list.status_code, 200, err_list.text)
        self.assertEqual(err_list.json()["total"], 1)
        err_id = err_list.json()["data"][0]["id"]

        err_get = self.client.get("/api/v1/errorlog/get", params={"id": err_id}, headers=self.admin_headers)
        self.assertEqual(err_get.status_code, 200, err_get.text)
        self.assertIn("simulated unhandled error", err_get.json()["data"]["exception_stack_trace"])

        err_proc = self.client.post(
            "/api/v1/errorlog/process",
            json={"id": err_id, "process_status": ErrorProcessStatus.PROCESSED.value},
            headers=self.admin_headers,
        )
        self.assertEqual(err_proc.status_code, 200, err_proc.text)
        self.assertEqual(err_proc.json()["data"]["process_status"], ErrorProcessStatus.PROCESSED.value)
        self.assertIsNotNone(err_proc.json()["data"]["process_user_id"])
        self.assertIsNotNone(err_proc.json()["data"]["process_time"])

        err_export = self.client.get("/api/v1/errorlog/export", headers=self.admin_headers)
        self.assertEqual(err_export.status_code, 200)
        self.assertTrue(err_export.content.startswith(b"\xef\xbb\xbf"))

        # 验证普通无权限角色访问管理日志与监控接口返回 403，而 /monitor/dashboard 仅需 DependAuth
        async def _get_normal_role_id() -> int:
            async with database.AsyncSessionLocal() as session:
                rid = await session.scalar(select(Role.id).where(Role.code == "user"))
                assert rid is not None
                return int(rid)

        normal_role_id = self.client.portal.call(_get_normal_role_id)
        self._create_user_via_api(
            username="plain_log_user",
            email="plain_log@example.com",
            password="PlainUser!123",
            role_ids=[normal_role_id],
        )
        plain_headers = {"token": self._login(self.client, "plain_log_user", "PlainUser!123")}
        for forbidden_url in (
            "/api/v1/online/list",
            "/api/v1/loginlog/list",
            "/api/v1/operatelog/list",
            "/api/v1/errorlog/list",
            "/api/v1/monitor/server",
        ):
            r_403 = self.client.get(forbidden_url, headers=plain_headers)
            self.assertEqual(r_403.status_code, 403, f"url={forbidden_url}: {r_403.text}")

    def test_07_health_readiness_server_monitor_and_dashboard(self):
        # 1) 公开健康检查与就绪探针
        health_resp = self.client.get("/health")
        self.assertEqual(health_resp.status_code, 200, health_resp.text)
        self.assertEqual(health_resp.json()["data"]["status"], "ok")

        ready_resp = self.client.get("/ready")
        self.assertEqual(ready_resp.status_code, 200, ready_resp.text)
        ready_data = ready_resp.json()["data"]
        self.assertEqual(ready_data["status"], "ready")
        self.assertEqual(ready_data["database"], "ok")
        self.assertEqual(ready_data["storage"], "ok")
        self.assertEqual(ready_data["backup"], "ok")

        # 异常路径测试：模拟不可写目录时 /ready 返回 503
        orig_storage_dir = settings.STORAGE_DIR
        settings.STORAGE_DIR = "/dev/null/cannot_create_dir"
        try:
            not_ready_resp = self.client.get("/ready")
            self.assertEqual(not_ready_resp.status_code, 503, not_ready_resp.text)
            self.assertEqual(not_ready_resp.json()["data"]["status"], "not_ready")
        finally:
            settings.STORAGE_DIR = orig_storage_dir

        # 2) 服务监控信息
        srv_resp = self.client.get("/api/v1/monitor/server", headers=self.admin_headers)
        self.assertEqual(srv_resp.status_code, 200, srv_resp.text)
        srv_data = srv_resp.json()["data"]
        self.assertGreaterEqual(srv_data["cpu"]["cores"], 1)
        self.assertGreater(srv_data["memory"]["total_bytes"], 0)
        self.assertGreaterEqual(len(srv_data["disks"]), 3)
        self.assertIn("PostgreSQL", srv_data["database"]["version"])
        self.assertGreater(srv_data["database"]["size_bytes"], 0)
        self.assertEqual(srv_data["app"]["version"], settings.VERSION)

        # 3) 准备站内信、备份、未处理异常、登录与操作数据，校验工作台真实统计
        async def _seed_dashboard_records() -> None:
            async with database.AsyncSessionLocal() as session:
                admin_id = await session.scalar(select(User.id).where(User.username == "admin"))
                assert admin_id is not None
                session.add(
                    NotifyMessage(
                        user_id=admin_id,
                        template_code="notice_broadcast",
                        template_nickname="系统公告",
                        template_content="测试未读消息",
                        template_type=NoticeType.ANNOUNCEMENT.value,
                        read_status=False,
                    )
                )
                session.add(
                    DbBackup(
                        filename="test_backup.dump",
                        file_path="data/backups/test_backup.dump",
                        file_size=2048,
                        trigger_type="manual",
                        status=BackupStatus.SUCCESS.value,
                        duration_ms=120,
                        created_by=admin_id,
                    )
                )
                session.add(
                    ErrorLog(
                        trace_id="trace-dash-unproc",
                        exception_name="ValueError",
                        exception_message="unprocessed error",
                        exception_stack_trace="traceback",
                        process_status=ErrorProcessStatus.UNPROCESSED.value,
                    )
                )
                session.add(
                    OperateLog(
                        trace_id="trace-dash-op",
                        user_id=admin_id,
                        username="admin",
                        type="dashboard",
                        sub_type=OperateType.OTHER.value,
                        action="工作台测试操作",
                        success=True,
                    )
                )
                await session.commit()

        self.client.portal.call(_seed_dashboard_records)

        dash_resp = self.client.get("/api/v1/monitor/dashboard", headers=self.admin_headers)
        self.assertEqual(dash_resp.status_code, 200, dash_resp.text)
        dash = dash_resp.json()["data"]
        self.assertGreaterEqual(dash["active_user_count"], 1)
        self.assertGreaterEqual(dash["total_user_count"], dash["active_user_count"])
        self.assertGreaterEqual(dash["unread_notify_count"], 1)
        self.assertGreaterEqual(dash["unprocessed_error_count"], 1)
        self.assertIsNotNone(dash["latest_backup"])
        self.assertEqual(dash["latest_backup"]["filename"], "test_backup.dump")
        self.assertEqual(len(dash["login_trend_7d"]), 7)
        self.assertGreaterEqual(len(dash["recent_operate_logs"]), 1)
        self.assertLessEqual(len(dash["recent_operate_logs"]), 5)

    def test_08_production_app_full_integration(self):
        """验证真实生产 app 的全量路由挂载、验证码/锁定/维护登录链路、会话闲置超时、Retry-After 与数据权限接线。"""
        from app import app as prod_app
        from app.models.admin import Api
        from app.models.post import Post
        from app.utils.jwt_utils import decode_token

        # 验证 HttpExcHandle 透传 Retry-After 响应头
        rate_limiter.reset("test_scope")
        for _ in range(3):
            self.assertEqual(self.client.get("/api/v1/test/limited").status_code, 200)
        limited_resp = self.client.get("/api/v1/test/limited")
        self.assertEqual(limited_resp.status_code, 429)
        self.assertIn("Retry-After", limited_resp.headers)
        rate_limiter.reset("test_scope")

        with TestClient(prod_app, raise_server_exceptions=False) as prod_client:
            # 1) 生产 app 根级健康检查
            self.assertEqual(prod_client.get("/health").status_code, 200)
            self.assertEqual(prod_client.get("/ready").status_code, 200)

            # 2) 登录获取 admin token 与普通用户 token，验证 /post/all 与 /monitor/dashboard 对普通用户放行
            admin_login = prod_client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
            )
            self.assertEqual(admin_login.status_code, 200, admin_login.text)
            admin_data = admin_login.json()["data"]
            self.assertFalse(admin_data["must_change_password"])
            admin_headers = {"token": admin_data["access_token"]}

            plain_login = prod_client.post(
                "/api/v1/base/access_token",
                json={"username": "plain_log_user", "password": "PlainUser!123"},
            )
            self.assertEqual(plain_login.status_code, 200, plain_login.text)
            plain_data = plain_login.json()["data"]
            plain_headers = {"token": plain_data["access_token"]}

            self.assertEqual(prod_client.get("/api/v1/post/all", headers=plain_headers).status_code, 200)
            self.assertEqual(prod_client.get("/api/v1/monitor/dashboard", headers=plain_headers).status_code, 200)
            self.assertEqual(prod_client.get("/api/v1/post/list", headers=plain_headers).status_code, 403)
            self.assertEqual(prod_client.get("/api/v1/monitor/server", headers=plain_headers).status_code, 403)

            # 3) 验证 /userinfo 返回 avatar、roles、must_change_password、preferences、dept_id
            userinfo = prod_client.get("/api/v1/base/userinfo", headers=admin_headers)
            self.assertEqual(userinfo.status_code, 200, userinfo.text)
            u_data = userinfo.json()["data"]
            for field in ("avatar", "roles", "must_change_password", "preferences", "dept_id"):
                self.assertIn(field, u_data)
            self.assertEqual(u_data["avatar"], "")

            # 4) 验证 /refresh_token 保留 session_id，且闲置超时后会话自动吊销并返回 401
            refresh_resp = prod_client.post(
                "/api/v1/base/refresh_token",
                json={"refresh_token": plain_data["refresh_token"]},
            )
            self.assertEqual(refresh_resp.status_code, 200, refresh_resp.text)
            refreshed_access = refresh_resp.json()["data"]["access_token"]
            plain_sid = decode_token(refreshed_access, expected_type="access").get("session_id")
            self.assertTrue(bool(plain_sid))

            async def _expire_session_idle() -> None:
                async with database.AsyncSessionLocal() as session:
                    await session.execute(
                        update(UserSession)
                        .where(UserSession.session_id == plain_sid)
                        .values(last_active_at=datetime.now(timezone.utc) - timedelta(minutes=180))
                    )
                    await session.commit()

            prod_client.portal.call(_expire_session_idle)
            idle_401 = prod_client.get("/api/v1/base/userinfo", headers={"token": refreshed_access})
            self.assertEqual(idle_401.status_code, 401, idle_401.text)
            refresh_401 = prod_client.post(
                "/api/v1/base/refresh_token",
                json={"refresh_token": plain_data["refresh_token"]},
            )
            self.assertEqual(refresh_401.status_code, 401, refresh_401.text)

            # 5) 验证验证码登录全流程（开启 captcha_enabled=true）
            old_cap = prod_client.portal.call(self._set_config, "security.captcha_enabled", "true")
            try:
                fail_no_cap = prod_client.post(
                    "/api/v1/base/access_token",
                    json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                )
                self.assertEqual(fail_no_cap.status_code, 400, fail_no_cap.text)

                cap_resp = prod_client.get("/api/v1/base/captcha")
                self.assertEqual(cap_resp.status_code, 200, cap_resp.text)
                cid = cap_resp.json()["data"]["captcha_id"]

                async def _read_cap_code() -> str:
                    async with database.AsyncSessionLocal() as session:
                        rec = await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == cid))
                        assert rec is not None
                        return rec.code

                ccode = prod_client.portal.call(_read_cap_code)
                ok_cap_login = prod_client.post(
                    "/api/v1/base/access_token",
                    json={
                        "username": "admin",
                        "password": TEST_ADMIN_PASSWORD,
                        "captcha_id": cid,
                        "captcha_code": ccode,
                    },
                )
                self.assertEqual(ok_cap_login.status_code, 200, ok_cap_login.text)
            finally:
                prod_client.portal.call(self._set_config, "security.captcha_enabled", old_cap)

            # 6) 验证登录失败 5 次触发 423 锁定，以及维护模式 503 拦截非超管
            lock_uid = self._create_user_via_api(
                username="prod_lock_user",
                email="prod_lock@example.com",
                password="ProdLock!123",
            )
            for _ in range(5):
                bad_pwd = prod_client.post(
                    "/api/v1/base/access_token",
                    json={"username": "prod_lock_user", "password": "WrongPassword!"},
                )
                self.assertEqual(bad_pwd.status_code, 400)
            locked_423 = prod_client.post(
                "/api/v1/base/access_token",
                json={"username": "prod_lock_user", "password": "ProdLock!123"},
            )
            self.assertEqual(locked_423.status_code, 423, locked_423.text)

            async def _unlock_user() -> None:
                async with database.AsyncSessionLocal() as session:
                    await clear_login_failures(session, "prod_lock_user")
                    await session.commit()

            prod_client.portal.call(_unlock_user)

            old_maint = prod_client.portal.call(self._set_config, "site.maintenance_mode", "true")
            try:
                maint_503 = prod_client.post(
                    "/api/v1/base/access_token",
                    json={"username": "prod_lock_user", "password": "ProdLock!123"},
                )
                self.assertEqual(maint_503.status_code, 503, maint_503.text)
                maint_su = prod_client.post(
                    "/api/v1/base/access_token",
                    json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                )
                self.assertEqual(maint_su.status_code, 200, maint_su.text)
            finally:
                prod_client.portal.call(self._set_config, "site.maintenance_mode", old_maint)

            # 7) 验证 /user/list 数据权限隔离、post_ids 返回及 /user/reset_password 吊销会话与操作日志
            post_resp = prod_client.post(
                "/api/v1/post/create",
                json={"code": "prod_test_post", "name": "集成测试岗位"},
                headers=admin_headers,
            )
            self.assertEqual(post_resp.status_code, 200, post_resp.text)

            async def _setup_scoped_user_and_post() -> tuple[int, str]:
                async with database.AsyncSessionLocal() as session:
                    p = await session.scalar(select(Post).where(Post.code == "prod_test_post"))
                    assert p is not None
                    u = await session.scalar(select(User).where(User.id == lock_uid))
                    assert u is not None
                    # 授予仅本人数据权限 + /api/v1/user/list 权限
                    r = Role(name="集成仅本人角色", code="prod_self_role", data_scope=5)
                    user_list_api = await session.scalar(
                        select(Api).where(Api.method == "GET", Api.path == "/api/v1/user/list")
                    )
                    assert user_list_api is not None
                    r.apis = [user_list_api]
                    session.add(r)
                    await session.flush()

                    loaded_u = await session.scalar(
                        select(User).options(selectinload(User.roles), selectinload(User.posts)).where(User.id == u.id)
                    )
                    assert loaded_u is not None
                    loaded_u.roles = [r]
                    loaded_u.posts = [p]
                    await session.commit()
                    return int(p.id), loaded_u.username

            pid, _ = prod_client.portal.call(_setup_scoped_user_and_post)

            scoped_login = prod_client.post(
                "/api/v1/base/access_token",
                json={"username": "prod_lock_user", "password": "ProdLock!123"},
            )
            self.assertEqual(scoped_login.status_code, 200, scoped_login.text)
            scoped_tok = scoped_login.json()["data"]["access_token"]

            scoped_list = prod_client.get(
                "/api/v1/user/list",
                params={"page": 1, "page_size": 50},
                headers={"token": scoped_tok},
            )
            self.assertEqual(scoped_list.status_code, 200, scoped_list.text)
            self.assertEqual(scoped_list.json()["total"], 1)
            self.assertEqual(scoped_list.json()["data"][0]["username"], "prod_lock_user")
            self.assertEqual(scoped_list.json()["data"][0]["post_ids"], [pid])

            # 重置密码后旧会话失效且记录 OperateLog
            reset_resp = prod_client.post(
                "/api/v1/user/reset_password",
                json={"user_id": lock_uid},
                headers=admin_headers,
            )
            self.assertEqual(reset_resp.status_code, 200, reset_resp.text)
            self.assertEqual(prod_client.get("/api/v1/base/userinfo", headers={"token": scoped_tok}).status_code, 401)

            async def _verify_reset_state() -> None:
                async with database.AsyncSessionLocal() as session:
                    active_sess = await session.scalar(
                        select(UserSession).where(
                            UserSession.user_id == lock_uid,
                            UserSession.revoked_at.is_(None),
                        )
                    )
                    self.assertIsNone(active_sess)
                    op = await session.scalar(
                        select(OperateLog)
                        .where(OperateLog.type == "user", OperateLog.biz_id == str(lock_uid))
                        .order_by(OperateLog.id.desc())
                        .limit(1)
                    )
                    self.assertIsNotNone(op)

            prod_client.portal.call(_verify_reset_state)

    def test_09_ip_whitelist_and_blacklist_access_control(self):
        """验证登录 IP 黑白名单（单 IP、CIDR 网段及非标准 IP 安全处理）与 LoginLog 记录。"""
        old_black = self.client.portal.call(
            self._set_config, "security.ip_blacklist", '["192.168.50.10", "10.20.0.0/16"]'
        )
        old_white = self.client.portal.call(self._set_config, "security.ip_whitelist", "[]")
        try:
            # 1) 黑名单单 IP 拦截并记录 LoginLog
            blk_single = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "192.168.50.10"},
            )
            self.assertEqual(blk_single.status_code, 403, blk_single.text)
            self.assertEqual(blk_single.json()["msg"], "当前 IP 不允许登录后台")

            async def _check_blocked_login_log() -> None:
                async with database.AsyncSessionLocal() as session:
                    rec = await session.scalar(
                        select(LoginLog)
                        .where(LoginLog.user_ip == "192.168.50.10", LoginLog.username == "admin")
                        .order_by(LoginLog.id.desc())
                        .limit(1)
                    )
                    assert rec is not None
                    self.assertEqual(rec.fail_reason, "当前 IP 不允许登录后台")
                    self.assertNotEqual(rec.result, LoginResult.SUCCESS.value)

            self.client.portal.call(_check_blocked_login_log)

            # 2) 黑名单 CIDR 网段拦截
            blk_cidr = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "10.20.88.9"},
            )
            self.assertEqual(blk_cidr.status_code, 403, blk_cidr.text)

            # 3) 未命中黑名单且白名单为空时正常放行
            allow_other = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "172.16.10.5"},
            )
            self.assertEqual(allow_other.status_code, 200, allow_other.text)

            # 4) 白名单（单 IP + CIDR）启用时仅放行命中 IP，非标准 IP（testclient）安全拒绝不崩溃
            self.client.portal.call(self._set_config, "security.ip_blacklist", "[]")
            self.client.portal.call(self._set_config, "security.ip_whitelist", '["127.0.0.1", "10.30.0.0/24"]')

            non_std_blocked = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
            )
            self.assertEqual(non_std_blocked.status_code, 403, non_std_blocked.text)

            not_in_white = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "192.168.1.99"},
            )
            self.assertEqual(not_in_white.status_code, 403, not_in_white.text)

            in_white_single = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "127.0.0.1"},
            )
            self.assertEqual(in_white_single.status_code, 200, in_white_single.text)

            in_white_cidr = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
                headers={"X-Forwarded-For": "10.30.0.42"},
            )
            self.assertEqual(in_white_cidr.status_code, 200, in_white_cidr.text)
        finally:
            self.client.portal.call(self._set_config, "security.ip_blacklist", old_black)
            self.client.portal.call(self._set_config, "security.ip_whitelist", old_white)

    def test_10_password_expiration_and_dept_operate_log_diff(self):
        async def _set_admin_pwd_updated_at(dt: datetime | None) -> datetime | None:
            async with database.AsyncSessionLocal() as session:
                admin = await session.scalar(select(User).where(User.username == "admin"))
                assert admin is not None
                prev = admin.password_updated_at
                admin.password_updated_at = dt
                await session.commit()
                return prev

        old_expire = self.client.portal.call(self._set_config, "security.password_expire_days", "30")
        prev_pwd_ts = self.client.portal.call(
            _set_admin_pwd_updated_at, datetime.now(timezone.utc) - timedelta(days=31)
        )
        try:
            login_resp = self.client.post(
                "/api/v1/base/access_token",
                json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
            )
            self.assertEqual(login_resp.status_code, 200, login_resp.text)
            self.assertTrue(login_resp.json()["data"]["must_change_password"])
        finally:
            self.client.portal.call(self._set_config, "security.password_expire_days", old_expire)
            self.client.portal.call(_set_admin_pwd_updated_at, prev_pwd_ts)

        # 验证部门更新操作日志记录 before/after diff
        headers = self.admin_headers
        create_resp = self.client.post(
            "/api/v1/dept/create",
            json={"name": "日志差异测试部", "desc": "before-desc", "sort": 9, "parent_id": 0},
            headers=headers,
        )
        self.assertEqual(create_resp.status_code, 200, create_resp.text)

        async def _get_dept_id() -> int:
            async with database.AsyncSessionLocal() as session:
                dept = await session.scalar(select(Dept).where(Dept.name == "日志差异测试部"))
                assert dept is not None
                return int(dept.id)

        dept_id = self.client.portal.call(_get_dept_id)
        try:
            upd_resp = self.client.post(
                "/api/v1/dept/update",
                json={"id": dept_id, "desc": "after-desc"},
                headers=headers,
            )
            self.assertEqual(upd_resp.status_code, 200, upd_resp.text)

            op_resp = self.client.get(
                "/api/v1/operatelog/list",
                params={"type": "dept", "sub_type": OperateType.UPDATE.value},
                headers=headers,
            )
            self.assertEqual(op_resp.status_code, 200, op_resp.text)
            items = op_resp.json()["data"]
            matched = [row for row in items if str(row.get("biz_id")) == str(dept_id)]
            self.assertTrue(matched, "未找到部门更新的 OperateLog")
            self.assertEqual(matched[0]["extra"]["changes"]["desc"], {"old": "before-desc", "new": "after-desc"})
        finally:
            self.client.delete("/api/v1/dept/delete", params={"dept_id": dept_id}, headers=headers)
