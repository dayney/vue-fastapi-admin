import unittest
from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import app
from app.core import database
from app.models.admin import User
from app.models.enums import CommonStatus
from app.schemas.login import JWTPayload
from app.settings.config import settings
from app.utils.jwt_utils import create_access_token
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database


class TestJwtDualTokenRefresh(unittest.TestCase):
    """验证登录双 Token 签发、类型隔离、dev 后门移除、token_version 吊销与禁用账号拦截全流程。"""

    @classmethod
    def setUpClass(cls):
        reset_test_database()
        seed_test_database()
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._client_cm.__exit__(None, None, None)

    def setUp(self):
        async def ensure_admin_active() -> int:
            async with database.AsyncSessionLocal() as session:
                await session.execute(
                    update(User)
                    .where(User.username == "admin")
                    .values(status=CommonStatus.NORMAL.value, token_version=1)
                )
                await session.commit()
                admin_id = await session.scalar(select(User.id).where(User.username == "admin"))
                assert admin_id is not None
                return int(admin_id)

        self.admin_id = self.client.portal.call(ensure_admin_active)

    def _login(self) -> dict:
        resp = self.client.post(
            "/api/v1/base/access_token",
            json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()["data"]

    def test_01_login_issues_access_and_refresh_tokens(self):
        data = self._login()
        self.assertIn("access_token", data)
        self.assertIn("refresh_token", data)
        self.assertEqual(data["username"], "admin")
        self.assertNotEqual(data["access_token"], data["refresh_token"])

        access_payload = jwt.decode(data["access_token"], settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        refresh_payload = jwt.decode(data["refresh_token"], settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        self.assertEqual(access_payload["token_type"], "access")
        self.assertEqual(refresh_payload["token_type"], "refresh")
        self.assertEqual(access_payload["token_version"], 1)
        self.assertGreater(refresh_payload["exp"], access_payload["exp"])

    def test_02_token_type_isolation_and_dev_backdoor_removed(self):
        # 彻底移除 token == "dev" 后门
        resp_dev = self.client.get("/api/v1/base/userinfo", headers={"token": "dev"})
        self.assertEqual(resp_dev.status_code, 401, resp_dev.text)

        data = self._login()
        # refresh_token 不能用于普通鉴权接口
        resp_user = self.client.get("/api/v1/base/userinfo", headers={"token": data["refresh_token"]})
        self.assertEqual(resp_user.status_code, 401, resp_user.text)

        # access_token 不能用于刷新接口
        resp_refresh = self.client.post("/api/v1/base/refresh_token", json={"refresh_token": data["access_token"]})
        self.assertEqual(resp_refresh.status_code, 401, resp_refresh.text)

    def test_03_expired_access_token_refreshes_and_succeeds(self):
        data = self._login()
        expired_access = create_access_token(
            data=JWTPayload(
                user_id=self.admin_id,
                username="admin",
                is_superuser=True,
                token_type="access",
                exp=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )

        # 过期的 access_token 触发 401
        resp_401 = self.client.get("/api/v1/base/userinfo", headers={"token": expired_access})
        self.assertEqual(resp_401.status_code, 401, resp_401.text)
        self.assertEqual(resp_401.json()["code"], 401)
        self.assertIn("trace_id", resp_401.json())
        self.assertTrue(bool(resp_401.headers.get("X-Request-ID")))

        # 使用合法的 refresh_token 换取新的 access_token（固定 refresh_token 不轮换）
        resp_refresh = self.client.post("/api/v1/base/refresh_token", json={"refresh_token": data["refresh_token"]})
        self.assertEqual(resp_refresh.status_code, 200, resp_refresh.text)
        refresh_data = resp_refresh.json()["data"]
        self.assertIn("access_token", refresh_data)
        self.assertNotIn("refresh_token", refresh_data)

        # 使用新签发的 access_token 重放请求成功
        resp_200 = self.client.get("/api/v1/base/userinfo", headers={"token": refresh_data["access_token"]})
        self.assertEqual(resp_200.status_code, 200, resp_200.text)
        self.assertEqual(resp_200.json()["data"]["username"], "admin")

    def test_04_invalid_or_expired_refresh_token_returns_401(self):
        expired_refresh = create_access_token(
            data=JWTPayload(
                user_id=self.admin_id,
                username="admin",
                is_superuser=True,
                token_type="refresh",
                exp=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )
        resp_expired = self.client.post("/api/v1/base/refresh_token", json={"refresh_token": expired_refresh})
        self.assertEqual(resp_expired.status_code, 401, resp_expired.text)

        resp_tampered = self.client.post("/api/v1/base/refresh_token", json={"refresh_token": "invalid.jwt.token"})
        self.assertEqual(resp_tampered.status_code, 401, resp_tampered.text)

    def test_05_inactive_user_and_token_version_mismatch_blocked(self):
        data = self._login()

        async def bump_version() -> None:
            async with database.AsyncSessionLocal() as session:
                await session.execute(update(User).where(User.username == "admin").values(token_version=2))
                await session.commit()

        self.client.portal.call(bump_version)
        resp_stale_ver = self.client.get("/api/v1/base/userinfo", headers={"token": data["access_token"]})
        self.assertEqual(resp_stale_ver.status_code, 401, resp_stale_ver.text)

        async def disable_admin() -> None:
            async with database.AsyncSessionLocal() as session:
                await session.execute(
                    update(User).where(User.username == "admin").values(status=CommonStatus.DISABLED.value)
                )
                await session.commit()

        self.client.portal.call(disable_admin)

        resp_auth = self.client.get("/api/v1/base/userinfo", headers={"token": data["access_token"]})
        resp_refresh = self.client.post("/api/v1/base/refresh_token", json={"refresh_token": data["refresh_token"]})
        self.assertEqual(resp_auth.status_code, 401, resp_auth.text)
        self.assertEqual(resp_refresh.status_code, 401, resp_refresh.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
