import shutil
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api import api_router
from app.api.v1.backups import backups_router
from app.api.v1.jobs import jobs_router
from app.api.v1.notices import notices_router
from app.api.v1.notify import notify_router
from app.controllers.notify import send_notify
from app.core import database
from app.core.exceptions import flush_pending_error_logs, register_exception_handlers
from app.core.init_app import make_middlewares
from app.core.middlewares import flush_pending_audit_logs
from app.core.scheduler import (
    JOB_HANDLERS,
    SCHEDULER_LOCK_NAMESPACE,
    JobHandlerSpec,
    next_run_time,
    scheduler,
    validate_cron,
)
from app.models.admin import Api, AuditLog, Dept, Role, User
from app.models.config import SysConfig
from app.models.enums import BackupStatus, CommonStatus, JobStatus, NoticeType
from app.models.file import FileRecord
from app.models.job import DbBackup, ScheduledJob
from app.models.log import ErrorLog, LoginLog, OperateLog
from app.models.security import LoginCaptcha, UserSession
from app.settings.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


def _build_test_app() -> FastAPI:
    """构建集成 Wave 2 基础设施与消息路由的独立测试应用（不触碰全局应用源码）。"""

    @asynccontextmanager
    async def test_lifespan(_app: FastAPI):
        yield
        await flush_pending_audit_logs()
        await flush_pending_error_logs()
        await database.engine.dispose()

    test_app = FastAPI(middleware=make_middlewares(), lifespan=test_lifespan)
    register_exception_handlers(test_app)
    test_app.include_router(api_router, prefix="/api")
    test_app.include_router(notices_router, prefix="/api/v1/notice")
    test_app.include_router(notify_router, prefix="/api/v1/notify")
    test_app.include_router(jobs_router, prefix="/api/v1/job")
    test_app.include_router(backups_router, prefix="/api/v1/backup")
    return test_app


class TestInfraAndMessaging(unittest.TestCase):
    """覆盖 Cron 调度器、5 个内置处理器、数据库备份告警、通知公告与站内信全流程测试。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        cls._temp_dir = tempfile.mkdtemp(prefix="vfa_infra_msg_test_")
        cls._orig_backup_dir = settings.BACKUP_DIR
        cls._orig_storage_dir = settings.STORAGE_DIR
        cls._orig_db_url = settings.DATABASE_URL
        settings.BACKUP_DIR = str(Path(cls._temp_dir) / "backups")
        settings.STORAGE_DIR = str(Path(cls._temp_dir) / "uploads")
        settings.DATABASE_URL = settings.TEST_DATABASE_URL
        Path(settings.BACKUP_DIR).mkdir(parents=True, exist_ok=True)
        Path(settings.STORAGE_DIR).mkdir(parents=True, exist_ok=True)

        cls.app = _build_test_app()
        cls._client_cm = TestClient(cls.app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login(cls.client, "admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}

    @classmethod
    def tearDownClass(cls):
        cls._client_cm.__exit__(None, None, None)
        settings.BACKUP_DIR = cls._orig_backup_dir
        settings.STORAGE_DIR = cls._orig_storage_dir
        settings.DATABASE_URL = cls._orig_db_url
        shutil.rmtree(cls._temp_dir, ignore_errors=True)

    @staticmethod
    def _login(client: TestClient, username: str, password: str) -> str:
        resp = client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    def _create_role(self, name: str, code: str) -> int:
        resp = self.client.post(
            "/api/v1/role/create",
            json={"name": name, "code": code, "desc": name},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _get_id() -> int:
            async with database.AsyncSessionLocal() as session:
                rid = await session.scalar(select(Role.id).where(Role.code == code, Role.deleted_at.is_(None)))
                assert rid is not None
                return int(rid)

        return self.client.portal.call(_get_id)

    def _create_dept(self, name: str, parent_id: int = 0) -> int:
        resp = self.client.post(
            "/api/v1/dept/create",
            json={"name": name, "parent_id": parent_id, "sort": 0, "desc": name},
            headers=self.admin_headers,
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _get_id() -> int:
            async with database.AsyncSessionLocal() as session:
                did = await session.scalar(select(Dept.id).where(Dept.name == name, Dept.deleted_at.is_(None)))
                assert did is not None
                return int(did)

        return self.client.portal.call(_get_id)

    def _create_user(
        self,
        *,
        username: str,
        email: str,
        password: str = "UserPass!2026",
        role_ids: list[int] | None = None,
        dept_id: int | None = None,
        status: int = CommonStatus.NORMAL.value,
        is_superuser: bool = False,
        expire_at: str | None = None,
    ) -> int:
        payload: dict[str, Any] = {
            "username": username,
            "email": email,
            "password": password,
            "status": status,
            "is_superuser": is_superuser,
            "role_ids": role_ids or [],
            "dept_id": dept_id,
        }
        if expire_at is not None:
            payload["expire_at"] = expire_at
        resp = self.client.post("/api/v1/user/create", json=payload, headers=self.admin_headers)
        self.assertEqual(resp.status_code, 200, resp.text)

        async def _get_id() -> int:
            async with database.AsyncSessionLocal() as session:
                uid = await session.scalar(select(User.id).where(User.username == username, User.deleted_at.is_(None)))
                assert uid is not None
                return int(uid)

        return self.client.portal.call(_get_id)

    # ------------------------------------------------------------------
    # 1. Cron 表达式解析与非法拦截测试
    # ------------------------------------------------------------------

    def test_01_cron_parser_and_validation(self):
        # 合法表达式与下一次运行时间计算
        base = datetime(2026, 5, 10, 14, 32, 45, tzinfo=timezone.utc)  # 2026-05-10 是周日 (cron dow=0)
        self.assertEqual(
            next_run_time("*/15 * * * *", after=base),
            datetime(2026, 5, 10, 14, 45, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_run_time("0 2 * * *", after=base),
            datetime(2026, 5, 11, 2, 0, 0, tzinfo=timezone.utc),
        )
        # 周日 0 与 7 等价，当前为周日 14:32，下一次周日 04:00 为 7 天后
        self.assertEqual(
            next_run_time("0 4 * * 0", after=base),
            datetime(2026, 5, 17, 4, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_run_time("0 4 * * 7", after=base),
            datetime(2026, 5, 17, 4, 0, 0, tzinfo=timezone.utc),
        )
        # 范围、列表与步长组合
        self.assertEqual(
            next_run_time("10-20/5 15 1,10,20 5 *", after=base),
            datetime(2026, 5, 10, 15, 10, 0, tzinfo=timezone.utc),
        )
        # 闰年 2 月 29 日跨年跳跃
        self.assertEqual(
            next_run_time("0 0 29 2 *", after=base),
            datetime(2028, 2, 29, 0, 0, 0, tzinfo=timezone.utc),
        )

        # 非法 Cron 表达式必须 Fail-Fast 抛出 ValueError
        bad_expressions = [
            "",
            "* * *",
            "* * * * * *",
            "60 * * * *",
            "0 24 * * *",
            "0 0 32 * *",
            "0 0 * 13 *",
            "0 0 * * 8",
            "*/0 * * * *",
            "20-10 * * * *",
            "abc * * * *",
            "0 0 31 2 *",
        ]
        for expr in bad_expressions:
            with self.assertRaises(ValueError, msg=f"非法 Cron 未被拦截: {expr!r}"):
                if expr == "0 0 31 2 *":
                    next_run_time(expr, after=base)
                else:
                    validate_cron(expr)

    def test_02_job_api_whitelist_and_crud(self):
        # 1) 获取可用处理器白名单
        resp_handlers = self.client.get("/api/v1/job/handlers", headers=self.admin_headers)
        self.assertEqual(resp_handlers.status_code, 200, resp_handlers.text)
        handler_names = {item["name"] for item in resp_handlers.json()["data"]}
        self.assertEqual(
            handler_names,
            {"db_backup", "log_cleanup", "file_orphan_cleanup", "account_expire", "session_cleanup"},
        )

        # 2) 非白名单处理器与非法 Cron 在创建时拦截
        resp_bad_handler = self.client.post(
            "/api/v1/job/create",
            json={
                "name": "非法处理器任务",
                "handler_name": "eval_shell",
                "cron_expression": "0 * * * *",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_bad_handler.status_code, 400, resp_bad_handler.text)

        resp_bad_cron = self.client.post(
            "/api/v1/job/create",
            json={
                "name": "非法Cron任务",
                "handler_name": "session_cleanup",
                "cron_expression": "99 * * * *",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_bad_cron.status_code, 400, resp_bad_cron.text)

        # 3) 正常创建、列表含 next_run_time、更新拦截、状态切换与删除
        resp_create = self.client.post(
            "/api/v1/job/create",
            json={
                "name": "测试清理会话任务",
                "handler_name": "session_cleanup",
                "handler_param": {},
                "cron_expression": "*/10 * * * *",
                "status": JobStatus.NORMAL.value,
                "remark": "测试创建",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_create.status_code, 200, resp_create.text)
        job_id = resp_create.json()["data"]["id"]

        resp_list = self.client.get(
            "/api/v1/job/list",
            params={"page": 1, "page_size": 20, "name": "测试清理会话任务"},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_list.status_code, 200, resp_list.text)
        items = resp_list.json()["data"]
        self.assertEqual(len(items), 1)
        self.assertTrue(bool(items[0]["next_run_time"]))

        # 更新时同样拦截非法 handler 与非法 cron
        self.assertEqual(
            self.client.post(
                "/api/v1/job/update",
                json={"id": job_id, "handler_name": "unknown_handler"},
                headers=self.admin_headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/job/update",
                json={"id": job_id, "cron_expression": "bad cron"},
                headers=self.admin_headers,
            ).status_code,
            400,
        )

        # 状态切换 NORMAL <-> PAUSED
        resp_toggle = self.client.post("/api/v1/job/toggle_status", json={"id": job_id}, headers=self.admin_headers)
        self.assertEqual(resp_toggle.status_code, 200, resp_toggle.text)
        self.assertEqual(resp_toggle.json()["data"]["status"], JobStatus.PAUSED.value)

        resp_del = self.client.delete("/api/v1/job/delete", params={"id": job_id}, headers=self.admin_headers)
        self.assertEqual(resp_del.status_code, 200, resp_del.text)

    # ------------------------------------------------------------------
    # 2. 4 个清理/过期内置处理器与调度日志、重试及咨询锁测试
    # ------------------------------------------------------------------

    def test_03_builtin_handlers_cleanup_and_expire(self):
        now = datetime.now(timezone.utc)

        # 准备测试数据：过期普通用户、未过期普通用户、过期超级管理员
        expired_uid = self._create_user(
            username="exp_user_01",
            email="exp_user_01@example.com",
            expire_at=(now - timedelta(hours=1)).isoformat(),
        )
        valid_uid = self._create_user(
            username="valid_user_01",
            email="valid_user_01@example.com",
            expire_at=(now + timedelta(days=5)).isoformat(),
        )
        expired_su_id = self._create_user(
            username="exp_su_01",
            email="exp_su_01@example.com",
            is_superuser=True,
            expire_at=(now - timedelta(hours=1)).isoformat(),
        )

        # 准备测试文件（孤儿、已绑定、头像引用、站点配置引用、24h 内未绑定）
        storage_root = Path(settings.STORAGE_DIR)
        orphan_path = storage_root / "orphan_old.txt"
        bound_path = storage_root / "bound_old.txt"
        avatar_path = storage_root / "avatar_old.txt"
        site_path = storage_root / "site_logo_old.png"
        recent_path = storage_root / "recent_unreferenced.txt"
        for p in (orphan_path, bound_path, avatar_path, site_path, recent_path):
            p.write_text("file-content", encoding="utf-8")

        async def seed_handler_fixtures() -> dict[str, int]:
            async with database.AsyncSessionLocal() as session:
                old_ts = now - timedelta(hours=30)
                recent_ts = now - timedelta(hours=2)

                f_orphan = FileRecord(
                    name="orphan_old.txt",
                    storage_path=str(orphan_path),
                    url="/api/v1/file/download/orphan",
                    mime_type="text/plain",
                    size=12,
                    biz_type=None,
                )
                f_bound = FileRecord(
                    name="bound_old.txt",
                    storage_path=str(bound_path),
                    url="/api/v1/file/download/bound",
                    mime_type="text/plain",
                    size=12,
                    biz_type="notice",
                )
                f_avatar = FileRecord(
                    name="avatar_old.txt",
                    storage_path=str(avatar_path),
                    url="/api/v1/file/download/avatar",
                    mime_type="text/plain",
                    size=12,
                    biz_type=None,
                )
                f_site = FileRecord(
                    name="site_logo_old.png",
                    storage_path=str(site_path),
                    url="/api/v1/file/download/site_logo",
                    mime_type="image/png",
                    size=12,
                    biz_type=None,
                )
                f_recent = FileRecord(
                    name="recent_unreferenced.txt",
                    storage_path=str(recent_path),
                    url="/api/v1/file/download/recent",
                    mime_type="text/plain",
                    size=12,
                    biz_type=None,
                )
                session.add_all([f_orphan, f_bound, f_avatar, f_site, f_recent])
                await session.flush()

                for f in (f_orphan, f_bound, f_avatar, f_site):
                    f.created_at = old_ts
                f_recent.created_at = recent_ts

                # 绑定用户头像与站点 logo
                exp_user = await session.scalar(select(User).where(User.id == valid_uid))
                assert exp_user is not None
                exp_user.avatar_file_id = f_avatar.id

                site_logo_cfg = await session.scalar(select(SysConfig).where(SysConfig.config_key == "site.logo"))
                assert site_logo_cfg is not None
                site_logo_cfg.value = f"/api/v1/file/download/{f_site.id}"

                # 准备过期会话与验证码（>7天 与 2天）
                sess_old = UserSession(
                    session_id="sess-old-8d",
                    user_id=valid_uid,
                    refresh_token_hash="hash-old",
                    expires_at=now - timedelta(days=8),
                )
                sess_keep = UserSession(
                    session_id="sess-keep-2d",
                    user_id=valid_uid,
                    refresh_token_hash="hash-keep",
                    expires_at=now - timedelta(days=2),
                )
                cap_old = LoginCaptcha(
                    captcha_id="cap-old-8d",
                    code="ABCD",
                    expires_at=now - timedelta(days=8),
                )
                cap_keep = LoginCaptcha(
                    captcha_id="cap-keep-2d",
                    code="EFGH",
                    expires_at=now - timedelta(days=2),
                )
                session.add_all([sess_old, sess_keep, cap_old, cap_keep])

                # 准备过期日志（95天前）与保留日志（1天前）
                old_log_ts = now - timedelta(days=95)
                recent_log_ts = now - timedelta(days=1)
                ll_old = LoginLog(username="old_login", created_at=old_log_ts)
                ll_keep = LoginLog(username="keep_login", created_at=recent_log_ts)
                ol_old = OperateLog(username="old_op", action="old", created_at=old_log_ts)
                ol_keep = OperateLog(username="keep_op", action="keep", created_at=recent_log_ts)
                al_old = AuditLog(user_id=0, username="old_audit", created_at=old_log_ts)
                al_keep = AuditLog(user_id=0, username="keep_audit", created_at=recent_log_ts)
                el_old = ErrorLog(exception_name="OldErr", created_at=old_log_ts)
                el_keep = ErrorLog(exception_name="KeepErr", created_at=recent_log_ts)
                session.add_all([ll_old, ll_keep, ol_old, ol_keep, al_old, al_keep, el_old, el_keep])

                await session.commit()
                return {
                    "orphan": f_orphan.id,
                    "bound": f_bound.id,
                    "avatar": f_avatar.id,
                    "site": f_site.id,
                    "recent": f_recent.id,
                }

        file_ids = self.client.portal.call(seed_handler_fixtures)

        # 通过 /job/run 依次触发 4 个内置任务并检查 JobLog
        jobs_resp = self.client.get("/api/v1/job/list", params={"page": 1, "page_size": 50}, headers=self.admin_headers)
        self.assertEqual(jobs_resp.status_code, 200, jobs_resp.text)
        job_by_handler = {item["handler_name"]: item["id"] for item in jobs_resp.json()["data"]}

        for handler_name in ("account_expire", "session_cleanup", "log_cleanup", "file_orphan_cleanup"):
            run_resp = self.client.post(
                "/api/v1/job/run",
                json={"id": job_by_handler[handler_name]},
                headers=self.admin_headers,
            )
            self.assertEqual(run_resp.status_code, 200, f"{handler_name}: {run_resp.text}")
            self.assertEqual(run_resp.json()["data"]["status"], JobStatus.SUCCESS.value)

        # 验证执行日志接口
        logs_resp = self.client.get(
            "/api/v1/job/logs",
            params={"page": 1, "page_size": 20, "handler_name": "account_expire"},
            headers=self.admin_headers,
        )
        self.assertEqual(logs_resp.status_code, 200, logs_resp.text)
        self.assertGreaterEqual(logs_resp.json()["total"], 1)

        # 验证数据库真实结果
        async def verify_results() -> None:
            async with database.AsyncSessionLocal() as session:
                u_exp = await session.scalar(select(User).where(User.id == expired_uid))
                u_val = await session.scalar(select(User).where(User.id == valid_uid))
                u_su = await session.scalar(select(User).where(User.id == expired_su_id))
                assert u_exp and u_val and u_su
                self.assertEqual(u_exp.status, CommonStatus.DISABLED.value)
                self.assertEqual(u_val.status, CommonStatus.NORMAL.value)
                self.assertEqual(u_su.status, CommonStatus.NORMAL.value)

                # 会话与验证码
                self.assertIsNone(
                    await session.scalar(select(UserSession).where(UserSession.session_id == "sess-old-8d"))
                )
                self.assertIsNotNone(
                    await session.scalar(select(UserSession).where(UserSession.session_id == "sess-keep-2d"))
                )
                self.assertIsNone(
                    await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == "cap-old-8d"))
                )
                self.assertIsNotNone(
                    await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == "cap-keep-2d"))
                )

                # 过期日志
                self.assertIsNone(await session.scalar(select(LoginLog).where(LoginLog.username == "old_login")))
                self.assertIsNotNone(await session.scalar(select(LoginLog).where(LoginLog.username == "keep_login")))
                self.assertIsNone(await session.scalar(select(OperateLog).where(OperateLog.username == "old_op")))
                self.assertIsNotNone(await session.scalar(select(OperateLog).where(OperateLog.username == "keep_op")))
                self.assertIsNone(await session.scalar(select(AuditLog).where(AuditLog.username == "old_audit")))
                self.assertIsNotNone(await session.scalar(select(AuditLog).where(AuditLog.username == "keep_audit")))
                self.assertIsNone(await session.scalar(select(ErrorLog).where(ErrorLog.exception_name == "OldErr")))
                self.assertIsNotNone(await session.scalar(select(ErrorLog).where(ErrorLog.exception_name == "KeepErr")))

                # 孤儿文件
                self.assertIsNone(await session.scalar(select(FileRecord).where(FileRecord.id == file_ids["orphan"])))
                self.assertFalse(orphan_path.exists())
                for keep_key, keep_path in (
                    ("bound", bound_path),
                    ("avatar", avatar_path),
                    ("site", site_path),
                    ("recent", recent_path),
                ):
                    self.assertIsNotNone(
                        await session.scalar(select(FileRecord).where(FileRecord.id == file_ids[keep_key])),
                        f"{keep_key} 不应被误删",
                    )
                    self.assertTrue(keep_path.exists())

        self.client.portal.call(verify_results)

    def test_04_scheduler_advisory_lock_tick_and_retry(self):
        # 1) 验证 pg_try_advisory_lock 防并发：外层连接抢占锁后 execute_job 返回 None
        async def verify_advisory_lock_and_tick() -> None:
            async with database.AsyncSessionLocal() as session:
                job = ScheduledJob(
                    name="测试咨询锁与重试任务",
                    handler_name="session_cleanup",
                    handler_param={},
                    cron_expression="15 10 * * *",
                    status=JobStatus.NORMAL.value,
                    retry_count=1,
                    retry_interval=0,
                    monitor_timeout=30,
                )
                session.add(job)
                await session.commit()
                await session.refresh(job)
                job_id = job.id

            lock_key = SCHEDULER_LOCK_NAMESPACE + job_id
            async with database.engine.connect() as conn:
                acquired = bool(await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": lock_key}))
                self.assertTrue(acquired)
                try:
                    skipped = await scheduler.execute_job(job_id, trigger_type="manual")
                    self.assertIsNone(skipped)
                finally:
                    await conn.scalar(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})

            # 释放锁后可正常执行
            log_ok = await scheduler.execute_job(job_id, trigger_type="manual")
            self.assertIsNotNone(log_ok)
            assert log_ok is not None
            self.assertEqual(log_ok.status, JobStatus.SUCCESS.value)

            # 2) 验证 tick_once 在匹配分钟触发一次、同分钟不重复触发
            tick_dt = datetime(2026, 6, 1, 10, 15, 20, tzinfo=timezone.utc)
            triggered_first = await scheduler.tick_once(tick_dt)
            self.assertIn(job_id, triggered_first)
            triggered_second = await scheduler.tick_once(tick_dt + timedelta(seconds=20))
            self.assertNotIn(job_id, triggered_second)

            # 3) 验证重试机制（第 1 次失败，第 2 次成功）
            attempts = {"count": 0}

            async def _flaky_handler(_session, _params):
                attempts["count"] += 1
                if attempts["count"] == 1:
                    raise RuntimeError("模拟瞬时故障")
                return {"retried": True}

            orig_spec = JOB_HANDLERS["session_cleanup"]
            JOB_HANDLERS["session_cleanup"] = JobHandlerSpec(
                name=orig_spec.name,
                label=orig_spec.label,
                description=orig_spec.description,
                func=_flaky_handler,
            )
            try:
                retry_log = await scheduler.execute_job(job_id, trigger_type="manual")
                self.assertIsNotNone(retry_log)
                assert retry_log is not None
                self.assertEqual(retry_log.status, JobStatus.SUCCESS.value)
                self.assertEqual(attempts["count"], 2)
            finally:
                JOB_HANDLERS["session_cleanup"] = orig_spec
                async with database.AsyncSessionLocal() as session:
                    row = await session.scalar(select(ScheduledJob).where(ScheduledJob.id == job_id))
                    if row is not None:
                        await session.delete(row)
                        await session.commit()

        self.client.portal.call(verify_advisory_lock_and_tick)

    # ------------------------------------------------------------------
    # 3. 数据库备份（真实 pg_dump / 打包 uploads / 过期清理 / 二次密码下载 / 失败告警）
    # ------------------------------------------------------------------

    def test_05_database_backup_real_download_restore_and_failure_alert(self):
        # 写入一条测试上传文件供 include_uploads=True 打包验证
        sample_upload = Path(settings.STORAGE_DIR) / "backup_sample.txt"
        sample_upload.write_text("upload-artifact", encoding="utf-8")

        # 写入一条超期备份记录以验证自动清理
        async def seed_expired_backup() -> int:
            old_file = Path(settings.BACKUP_DIR) / "expired_old.dump"
            old_file.write_bytes(b"old-backup")
            async with database.AsyncSessionLocal() as session:
                old_row = DbBackup(
                    filename="expired_old.dump",
                    file_path=str(old_file),
                    file_size=10,
                    include_uploads=False,
                    trigger_type="manual",
                    status=BackupStatus.SUCCESS.value,
                    created_at=datetime.now(timezone.utc) - timedelta(days=45),
                )
                session.add(old_row)
                await session.commit()
                return old_row.id

        expired_backup_id = self.client.portal.call(seed_expired_backup)

        # 1) 真实 pg_dump 备份（不含 uploads）
        resp_dump = self.client.post(
            "/api/v1/backup/create",
            json={"include_uploads": False},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_dump.status_code, 200, resp_dump.text)
        dump_data = resp_dump.json()["data"]
        self.assertEqual(dump_data["status"], BackupStatus.SUCCESS.value)
        self.assertTrue(dump_data["filename"].endswith(".dump"))
        self.assertGreater(dump_data["file_size"], 0)
        self.assertTrue(Path(dump_data["file_path"]).is_file())

        # 验证过期备份已被自动清理
        async def check_expired_cleaned() -> None:
            async with database.AsyncSessionLocal() as session:
                row = await session.scalar(select(DbBackup).where(DbBackup.id == expired_backup_id))
                self.assertIsNone(row)
                self.assertFalse((Path(settings.BACKUP_DIR) / "expired_old.dump").exists())

        self.client.portal.call(check_expired_cleaned)

        # 2) 真实 pg_dump + 打包 uploads (.tar.gz)
        resp_tar = self.client.post(
            "/api/v1/backup/create",
            json={"include_uploads": True},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_tar.status_code, 200, resp_tar.text)
        tar_data = resp_tar.json()["data"]
        self.assertEqual(tar_data["status"], BackupStatus.SUCCESS.value)
        self.assertTrue(tar_data["filename"].endswith(".tar.gz"))
        self.assertGreater(tar_data["file_size"], 0)

        # 3) 只读恢复指引（含命令、无明文密码）
        resp_guide = self.client.get(
            f"/api/v1/backup/restore_guide/{tar_data['id']}",
            headers=self.admin_headers,
        )
        self.assertEqual(resp_guide.status_code, 200, resp_guide.text)
        guide = resp_guide.json()["data"]
        self.assertTrue(any("pg_restore" in cmd for cmd in guide["commands"]))
        self.assertTrue(any("tar -xzf" in cmd for cmd in guide["commands"]))
        self.assertNotIn("admin123", str(guide))

        # 4) 下载备份权限与二次密码校验
        # 无密码 -> 400
        self.assertEqual(
            self.client.get(f"/api/v1/backup/download/{dump_data['id']}", headers=self.admin_headers).status_code,
            400,
        )
        # 错误密码 -> 403
        self.assertEqual(
            self.client.get(
                f"/api/v1/backup/download/{dump_data['id']}",
                params={"password": "WrongPassword!"},
                headers=self.admin_headers,
            ).status_code,
            403,
        )
        # 非超管用户即使被授予接口权限也不允许下载 -> 403
        dl_path = f"/api/v1/backup/download/{dump_data['id']}"

        async def seed_download_api() -> None:
            async with database.AsyncSessionLocal() as session:
                session.add(Api(path=dl_path, method="GET", summary="下载备份", tags="数据库备份"))
                await session.commit()

        self.client.portal.call(seed_download_api)
        dl_role_id = self._create_role("备份下载测试角色", "backup_dl_role")
        self.assertEqual(
            self.client.post(
                "/api/v1/role/authorized",
                json={
                    "id": dl_role_id,
                    "menu_ids": [],
                    "api_infos": [{"method": "GET", "path": dl_path}],
                },
                headers=self.admin_headers,
            ).status_code,
            200,
        )
        self._create_user(
            username="non_su_backup",
            email="non_su_backup@example.com",
            password="UserPass!2026",
            role_ids=[dl_role_id],
        )
        non_su_headers = {"token": self._login(self.client, "non_su_backup", "UserPass!2026")}
        resp_non_su = self.client.get(
            dl_path,
            params={"password": "UserPass!2026"},
            headers=non_su_headers,
        )
        self.assertEqual(resp_non_su.status_code, 403)
        self.assertEqual(resp_non_su.json()["msg"], "仅超级管理员允许下载数据库备份")

        # 超管 + 正确二次密码 -> 200 FileResponse
        resp_dl = self.client.get(
            f"/api/v1/backup/download/{dump_data['id']}",
            headers={**self.admin_headers, "X-Confirm-Password": TEST_ADMIN_PASSWORD},
        )
        self.assertEqual(resp_dl.status_code, 200, resp_dl.text)
        self.assertEqual(len(resp_dl.content), dump_data["file_size"])

        # 5) 备份列表与删除（同时清理物理文件）
        resp_list = self.client.get("/api/v1/backup/list", headers=self.admin_headers)
        self.assertEqual(resp_list.status_code, 200, resp_list.text)
        self.assertGreaterEqual(resp_list.json()["total"], 2)

        resp_del = self.client.delete(
            "/api/v1/backup/delete",
            params={"id": tar_data["id"]},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_del.status_code, 200, resp_del.text)
        self.assertFalse(Path(tar_data["file_path"]).exists())

        # 6) 备份失败时写入 DbBackup(FAILED)、脱敏密码并发送超管告警站内信
        fake_proc = AsyncMock()
        fake_proc.returncode = 1
        fake_proc.communicate = AsyncMock(
            return_value=(b"", b"pg_dump: error: connection to postgresql://root:admin123@localhost:5432 failed")
        )
        with patch("app.controllers.backup.asyncio.create_subprocess_exec", return_value=fake_proc):
            resp_fail = self.client.post(
                "/api/v1/backup/create",
                json={"include_uploads": False},
                headers=self.admin_headers,
            )
        self.assertEqual(resp_fail.status_code, 500, resp_fail.text)
        fail_data = resp_fail.json()["data"]
        self.assertEqual(fail_data["status"], BackupStatus.FAILED.value)
        self.assertNotIn("admin123", fail_data["error_msg"])
        self.assertIn("***", fail_data["error_msg"])

        # 检查超管收到 backup_failed 站内信
        resp_my_notify = self.client.get(
            "/api/v1/notify/my/list",
            params={"read_status": False},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_my_notify.status_code, 200, resp_my_notify.text)
        alert_msgs = [m for m in resp_my_notify.json()["data"] if m["template_code"] == "backup_failed"]
        self.assertGreaterEqual(len(alert_msgs), 1)
        self.assertIn(fail_data["filename"], alert_msgs[0]["template_content"])

    # ------------------------------------------------------------------
    # 4. 通知公告发布范围推送 + 站内信模板与已读流转测试
    # ------------------------------------------------------------------

    def test_06_notice_publish_scopes_and_notify_lifecycle(self):
        # 构建部门树（父部门 -> 子部门）与角色
        parent_dept = self._create_dept("消息测试父部门")
        child_dept = self._create_dept("消息测试子部门", parent_id=parent_dept)
        other_dept = self._create_dept("消息测试其他部门")
        target_role = self._create_role("公告目标角色", "notice_target_role")

        u_parent = self._create_user(
            username="msg_parent_user",
            email="msg_parent@example.com",
            dept_id=parent_dept,
            role_ids=[target_role],
        )
        self._create_user(
            username="msg_child_user",
            email="msg_child@example.com",
            dept_id=child_dept,
        )
        u_other = self._create_user(
            username="msg_other_user",
            email="msg_other@example.com",
            dept_id=other_dept,
        )
        self._create_user(
            username="msg_disabled_user",
            email="msg_disabled@example.com",
            dept_id=parent_dept,
            status=CommonStatus.DISABLED.value,
        )

        parent_headers = {"token": self._login(self.client, "msg_parent_user", "UserPass!2026")}
        child_headers = {"token": self._login(self.client, "msg_child_user", "UserPass!2026")}
        other_headers = {"token": self._login(self.client, "msg_other_user", "UserPass!2026")}

        # 权限隔离验证：普通用户无权调用管理员接口(403)，但可访问个人消息与最新未读公告(200)
        self.assertEqual(self.client.get("/api/v1/notify/list", headers=parent_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/notice/list", headers=parent_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/notify/my/unread_count", headers=parent_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/notice/latest_unread", headers=parent_headers).status_code, 200)

        # 1) 创建公告并以 target_scope="dept"（含下级）发布
        resp_c1 = self.client.post(
            "/api/v1/notice/create",
            json={
                "title": "部门级维护通知",
                "content": "<p>今晚 23:00 进行<strong>节点升级</strong>。</p>",
                "type": NoticeType.NOTICE.value,
                "is_top": False,
                "target_scope": "dept",
                "target_ids": [parent_dept],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_c1.status_code, 200, resp_c1.text)
        notice_dept_id = resp_c1.json()["data"]["id"]

        resp_pub1 = self.client.post(
            "/api/v1/notice/publish",
            json={"id": notice_dept_id},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_pub1.status_code, 200, resp_pub1.text)
        self.assertEqual(resp_pub1.json()["data"]["target_count"], 2)  # u_parent + u_child（停用用户除外）

        self.assertEqual(
            self.client.get("/api/v1/notify/my/unread_count", headers=parent_headers).json()["data"]["count"], 1
        )
        self.assertEqual(
            self.client.get("/api/v1/notify/my/unread_count", headers=child_headers).json()["data"]["count"], 1
        )
        self.assertEqual(
            self.client.get("/api/v1/notify/my/unread_count", headers=other_headers).json()["data"]["count"], 0
        )

        # 2) 创建置顶全员公告并发布 -> latest_unread 优先返回置顶公告
        resp_c2 = self.client.post(
            "/api/v1/notice/create",
            json={
                "title": "全员置顶重要公告",
                "content": "请所有成员本周内完成密码更新。",
                "type": NoticeType.ANNOUNCEMENT.value,
                "is_top": True,
                "target_scope": "all",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_c2.status_code, 200, resp_c2.text)
        notice_top_id = resp_c2.json()["data"]["id"]

        resp_pub2 = self.client.post(
            "/api/v1/notice/publish",
            json={"id": notice_top_id},
            headers=self.admin_headers,
        )
        self.assertEqual(resp_pub2.status_code, 200, resp_pub2.text)

        latest_resp = self.client.get("/api/v1/notice/latest_unread", headers=parent_headers)
        self.assertEqual(latest_resp.status_code, 200, latest_resp.text)
        latest_data = latest_resp.json()["data"]
        self.assertIsNotNone(latest_data)
        self.assertEqual(latest_data["id"], notice_top_id)
        top_msg_id = latest_data["notify_message_id"]

        # 3) 站内信已读流转（单条已读 -> 跨用户隔离 -> 全部已读 -> latest_unread 清空）
        # u_child 尝试已读 u_parent 的消息 -> 404
        self.assertEqual(
            self.client.post("/api/v1/notify/my/read", json={"id": top_msg_id}, headers=child_headers).status_code,
            404,
        )
        # u_parent 标记置顶公告已读 -> latest_unread 降级为部门普通通知
        resp_read = self.client.post("/api/v1/notify/my/read", json={"id": top_msg_id}, headers=parent_headers)
        self.assertEqual(resp_read.status_code, 200, resp_read.text)
        self.assertTrue(resp_read.json()["data"]["read_status"])
        self.assertIsNotNone(resp_read.json()["data"]["read_time"])

        next_latest = self.client.get("/api/v1/notice/latest_unread", headers=parent_headers).json()["data"]
        self.assertEqual(next_latest["id"], notice_dept_id)

        # u_parent 全部标记已读 -> 未读数归 0 且 latest_unread 为 None
        resp_read_all = self.client.post("/api/v1/notify/my/read_all", headers=parent_headers)
        self.assertEqual(resp_read_all.status_code, 200, resp_read_all.text)
        self.assertEqual(
            self.client.get("/api/v1/notify/my/unread_count", headers=parent_headers).json()["data"]["count"], 0
        )
        self.assertIsNone(self.client.get("/api/v1/notice/latest_unread", headers=parent_headers).json()["data"])

        # 4) target_scope="role" 发布测试
        resp_c3 = self.client.post(
            "/api/v1/notice/create",
            json={
                "title": "角色专属通知",
                "content": "仅角色成员可见",
                "type": NoticeType.NOTICE.value,
                "target_scope": "role",
                "target_ids": [target_role],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_c3.status_code, 200, resp_c3.text)
        notice_role_id = resp_c3.json()["data"]["id"]
        resp_pub3 = self.client.post("/api/v1/notice/publish", json={"id": notice_role_id}, headers=self.admin_headers)
        self.assertEqual(resp_pub3.status_code, 200, resp_pub3.text)
        self.assertEqual(resp_pub3.json()["data"]["target_count"], 1)
        self.assertEqual(
            self.client.get("/api/v1/notify/my/unread_count", headers=parent_headers).json()["data"]["count"], 1
        )

        # 5) 管理员站内信列表与公告更新/删除
        admin_notify_list = self.client.get(
            "/api/v1/notify/list",
            params={"user_id": u_parent},
            headers=self.admin_headers,
        )
        self.assertEqual(admin_notify_list.status_code, 200, admin_notify_list.text)
        self.assertGreaterEqual(admin_notify_list.json()["total"], 3)

        self.assertEqual(
            self.client.post(
                "/api/v1/notice/update",
                json={"id": notice_role_id, "title": "角色专属通知-已更新"},
                headers=self.admin_headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/v1/notice/get", params={"id": notice_role_id}, headers=self.admin_headers).json()[
                "data"
            ]["title"],
            "角色专属通知-已更新",
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/notice/delete", params={"id": notice_role_id}, headers=self.admin_headers
            ).status_code,
            200,
        )

        # 6) 站内信模板 CRUD 与 send_notify Fail-Fast 校验
        resp_tpl_create = self.client.post(
            "/api/v1/notify/template/create",
            json={
                "code": "custom_alert",
                "name": "自定义告警模板",
                "nickname": "告警中心",
                "content": "服务 {service} 触发 {level} 告警",
                "type": NoticeType.NOTICE.value,
            },
            headers=self.admin_headers,
        )
        self.assertEqual(resp_tpl_create.status_code, 200, resp_tpl_create.text)
        tpl_id = resp_tpl_create.json()["data"]["id"]
        self.assertEqual(resp_tpl_create.json()["data"]["params"], ["service", "level"])

        # 重复编码拦截
        self.assertEqual(
            self.client.post(
                "/api/v1/notify/template/create",
                json={
                    "code": "custom_alert",
                    "name": "重复编码",
                    "content": "hi {x}",
                },
                headers=self.admin_headers,
            ).status_code,
            400,
        )

        # send_notify 正常发送与缺失参数 Fail-Fast ValueError
        async def verify_send_notify() -> None:
            async with database.AsyncSessionLocal() as session:
                msgs = await send_notify(
                    session,
                    user_ids=[u_other],
                    template_code="custom_alert",
                    params={"service": "auth-api", "level": "HIGH"},
                )
                self.assertEqual(len(msgs), 1)
                self.assertEqual(msgs[0].template_content, "服务 auth-api 触发 HIGH 告警")

                with self.assertRaises(ValueError):
                    await send_notify(
                        session,
                        user_ids=[u_other],
                        template_code="custom_alert",
                        params={"service": "auth-api"},  # 缺失 level
                    )
                with self.assertRaises(ValueError):
                    await send_notify(
                        session,
                        user_ids=[u_other],
                        template_code="not_exist_tpl",
                        params={},
                    )
                await session.commit()

        self.client.portal.call(verify_send_notify)

        # 内置模板禁止修改编码与删除
        tpl_list = self.client.get(
            "/api/v1/notify/template/list",
            params={"code": "backup_failed"},
            headers=self.admin_headers,
        ).json()["data"]
        builtin_tpl_id = tpl_list[0]["id"]
        self.assertEqual(
            self.client.post(
                "/api/v1/notify/template/update",
                json={"id": builtin_tpl_id, "code": "hacked_code"},
                headers=self.admin_headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/notify/template/delete",
                params={"id": builtin_tpl_id},
                headers=self.admin_headers,
            ).status_code,
            400,
        )

        # 自定义模板更新与删除
        self.assertEqual(
            self.client.post(
                "/api/v1/notify/template/update",
                json={"id": tpl_id, "name": "自定义告警模板V2"},
                headers=self.admin_headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/notify/template/delete",
                params={"id": tpl_id},
                headers=self.admin_headers,
            ).status_code,
            200,
        )
