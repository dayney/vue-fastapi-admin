import asyncio
import csv
import io
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from app.controllers.config import config_controller
from app.controllers.dept import dept_controller
from app.core import database
from app.core.data_scope import invalidate_permission_cache
from app.models.admin import Api, Role, User
from app.models.agent import AIConversation, AIModelConfig, AIUsageLog
from app.models.config import SysConfig
from app.models.enums import CommonStatus, DataScope
from app.schemas.ai_analytics import AnalyticsGranularity
from app.schemas.depts import DeptCreate
from app.services.agent.analytics import (
    DateWindow,
    _build_buckets,
    _is_full_natural_month,
    _previous_month_window,
    _yoy_month_window,
    calc_growth,
)
from tests.conftest import TEST_ADMIN_PASSWORD, reset_test_database, seed_test_database

_SH_TZ = ZoneInfo("Asia/Shanghai")


def _sh_utc(year: int, month: int, day: int, hour: int = 10, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=_SH_TZ).astimezone(timezone.utc)


class TestAnalyticsUnitHelpers(unittest.TestCase):
    """纯函数单元测试：除零安全、自然月/自定义周期对齐、时间桶划分。"""

    def test_calc_growth_zero_safety(self) -> None:
        self.assertEqual(calc_growth(10, 0), (None, True))
        self.assertEqual(calc_growth(Decimal("0.0001"), Decimal("0")), (None, True))
        self.assertEqual(calc_growth(0, 0), (0.0, False))
        self.assertEqual(calc_growth(Decimal("0"), Decimal("0")), (0.0, False))
        self.assertEqual(calc_growth(150, 100), (50.0, False))
        self.assertEqual(calc_growth(75, 100), (-25.0, False))
        self.assertEqual(calc_growth(Decimal("1"), Decimal("3")), (-66.67, False))

    def test_period_month_alignment_and_leap_year(self) -> None:
        self.assertTrue(_is_full_natural_month(date(2026, 12, 1), date(2026, 12, 31)))
        self.assertTrue(_is_full_natural_month(date(2024, 2, 1), date(2024, 2, 29)))
        self.assertFalse(_is_full_natural_month(date(2026, 12, 1), date(2026, 12, 15)))
        self.assertFalse(_is_full_natural_month(date(2026, 11, 1), date(2026, 12, 31)))

        # 跨年 1 月 -> 上年 12 月
        self.assertEqual(
            _previous_month_window(date(2026, 1, 1)),
            DateWindow(start=date(2025, 12, 1), end=date(2025, 12, 31)),
        )
        # 闰年 2 月 -> 上年 2 月 28 日
        self.assertEqual(
            _yoy_month_window(date(2024, 2, 1)),
            DateWindow(start=date(2023, 2, 1), end=date(2023, 2, 28)),
        )

    def test_buckets_generation(self) -> None:
        win = DateWindow(start=date(2026, 12, 1), end=date(2026, 12, 10))
        day_buckets = _build_buckets(win, AnalyticsGranularity.DAY)
        self.assertEqual(len(day_buckets), 10)
        self.assertEqual(day_buckets[0][0], "2026-12-01")
        self.assertEqual(day_buckets[-1][0], "2026-12-10")

        week_buckets = _build_buckets(win, AnalyticsGranularity.WEEK)
        self.assertEqual(len(week_buckets), 2)

        cross_month = DateWindow(start=date(2026, 11, 20), end=date(2026, 12, 10))
        month_buckets = _build_buckets(cross_month, AnalyticsGranularity.MONTH)
        self.assertEqual([b[0] for b in month_buckets], ["2026-11", "2026-12"])


class TestAIAnalyticsIntegration(unittest.TestCase):
    """Phase 5 集成测试：权限隔离、闭包归集与下钻、快照不可篡改、YoY/MoM 对齐、多币种折算与 CSV 导出。"""

    @classmethod
    def setUpClass(cls) -> None:
        reset_test_database()
        seed_test_database()
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()
        cls.admin_token = cls._login("admin", TEST_ADMIN_PASSWORD)
        cls.admin_headers = {"token": cls.admin_token}
        cls._seed_fixtures()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)

    @classmethod
    def _login(cls, username: str, password: str) -> str:
        resp = cls.client.post("/api/v1/base/access_token", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        return resp.json()["data"]["access_token"]

    @classmethod
    def _seed_fixtures(cls) -> None:
        async def _setup() -> dict[str, int]:
            async with database.AsyncSessionLocal() as session:
                # 1. 创建多级部门：财务部 -> 应付组 / 应收组，另建独立研发部
                fin = await dept_controller.create_dept(session, DeptCreate(name="财务部_统计测试", parent_id=0))
                ap = await dept_controller.create_dept(session, DeptCreate(name="应付组_统计测试", parent_id=fin.id))
                ar = await dept_controller.create_dept(session, DeptCreate(name="应收组_统计测试", parent_id=fin.id))
                rd = await dept_controller.create_dept(session, DeptCreate(name="研发部_统计测试", parent_id=0))

                # 2. 创建模型配置（后续修改单价检验历史账单不被篡改）
                gemini = AIModelConfig(
                    code="gemini-analytics-test",
                    name="Gemini Flash Test",
                    provider_type="gemini_openai",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    model_name="gemini-2.5-flash",
                    is_local=False,
                    input_price_per_million=Decimal("1.0000"),
                    output_price_per_million=Decimal("2.0000"),
                    currency="USD",
                    status=CommonStatus.NORMAL.value,
                )
                local_qwen = AIModelConfig(
                    code="ollama-analytics-test",
                    name="Ollama Qwen Test",
                    provider_type="ollama",
                    base_url="http://127.0.0.1:11434/v1",
                    model_name="qwen2.5:14b",
                    is_local=True,
                    input_price_per_million=Decimal("0.0000"),
                    output_price_per_million=Decimal("0.0000"),
                    currency="CNY",
                    status=CommonStatus.NORMAL.value,
                )
                session.add_all([gemini, local_qwen])
                await session.flush()

                # 3. 创建角色：普通角色（无 analytics API）、部门主管角色（全部 analytics API + DEPT_AND_CHILD）
                analytics_apis = list(
                    (await session.scalars(select(Api).where(Api.path.like("/api/v1/ai-analytics/%")))).all()
                )
                assert len(analytics_apis) == 6, f"预期 6 个 ai-analytics API，实际 {len(analytics_apis)}"

                normal_role = Role(
                    name="普通查看员_统计测试",
                    code="normal_analytics_test",
                    data_scope=DataScope.SELF.value,
                    status=CommonStatus.NORMAL.value,
                )
                manager_role = Role(
                    name="财务主管_统计测试",
                    code="fin_mgr_analytics_test",
                    data_scope=DataScope.DEPT_AND_CHILD.value,
                    status=CommonStatus.NORMAL.value,
                    apis=analytics_apis,
                )
                session.add_all([normal_role, manager_role])
                await session.flush()

                # 4. 创建测试用户
                user_normal = User(
                    username="stat_normal",
                    email="stat_normal@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=fin.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                    roles=[normal_role],
                )
                user_fin_mgr = User(
                    username="stat_fin_mgr",
                    email="stat_fin_mgr@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=fin.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                    roles=[manager_role],
                )
                user_ap = User(
                    username="stat_ap_emp",
                    email="stat_ap@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=ap.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                user_rd = User(
                    username="stat_rd_emp",
                    email="stat_rd@example.com",
                    password="$argon2id$v=19$m=65536,t=3,p=4$dummy",
                    dept_id=rd.id,
                    status=CommonStatus.NORMAL.value,
                    is_superuser=False,
                )
                session.add_all([user_normal, user_fin_mgr, user_ap, user_rd])
                await session.flush()

                # 5. 创建会话（后续软删除检验账单不丢失）
                conv = AIConversation(user_id=user_ap.id, title="待删除测试会话")
                session.add(conv)
                await session.flush()

                # 6. 确保参考汇率固定为 7.20
                rate_cfg = await session.scalar(select(SysConfig).where(SysConfig.config_key == "ai.usd_to_cny_rate"))
                assert rate_cfg is not None
                rate_cfg.value = "7.20"
                config_controller.invalidate_cache()

                # 7. 构造跨年/跨月测试流水（单位精确到 Decimal）
                # 本期：2026-12（完整自然月）；环比基期：2026-11；同比基期：2025-12
                logs = [
                    # --- 本期 2026-12 ---
                    # 财务部本级直属：USD 1.00 (= CNY 7.20)，1 次
                    AIUsageLog(
                        trace_id="t-fin-curr-1",
                        conversation_id=None,
                        user_id=user_fin_mgr.id,
                        username="stat_fin_mgr",
                        dept_id=fin.id,
                        dept_name="财务部_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=1000,
                        completion_tokens=500,
                        total_tokens=1500,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("1.000000"),
                        latency_ms=300,
                        status="success",
                        created_at=_sh_utc(2026, 12, 5, 10),
                    ),
                    # 应付组：2 次调用但同一 trace_id（1 轮对话），USD 2.00 (= CNY 14.40)
                    AIUsageLog(
                        trace_id="t-ap-curr-1",
                        conversation_id=conv.id,
                        user_id=user_ap.id,
                        username="stat_ap_emp",
                        dept_id=ap.id,
                        dept_name="应付组_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=2000,
                        completion_tokens=1000,
                        total_tokens=3000,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("1.500000"),
                        latency_ms=420,
                        status="success",
                        created_at=_sh_utc(2026, 12, 8, 11),
                    ),
                    AIUsageLog(
                        trace_id="t-ap-curr-1",
                        conversation_id=conv.id,
                        user_id=user_ap.id,
                        username="stat_ap_emp",
                        dept_id=ap.id,
                        dept_name="应付组_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=500,
                        completion_tokens=500,
                        total_tokens=1000,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("0.500000"),
                        latency_ms=260,
                        status="success",
                        created_at=_sh_utc(2026, 12, 8, 11, 1),
                    ),
                    # 应收组：CNY 3.60 (= USD 0.50)，1 次
                    AIUsageLog(
                        trace_id="t-ar-curr-1",
                        conversation_id=None,
                        user_id=user_ap.id,
                        username="stat_ap_emp",
                        dept_id=ar.id,
                        dept_name="应收组_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=800,
                        completion_tokens=200,
                        total_tokens=1000,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="CNY",
                        cost_amount=Decimal("3.600000"),
                        latency_ms=200,
                        status="success",
                        created_at=_sh_utc(2026, 12, 12, 9),
                    ),
                    # 研发部：本地免费模型 1 次 + 外部付费 USD 10.00 (= CNY 72.00) 1 次
                    AIUsageLog(
                        trace_id="t-rd-curr-1",
                        conversation_id=None,
                        user_id=user_rd.id,
                        username="stat_rd_emp",
                        dept_id=rd.id,
                        dept_name="研发部_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=5000,
                        completion_tokens=2500,
                        total_tokens=7500,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("10.000000"),
                        latency_ms=800,
                        status="success",
                        created_at=_sh_utc(2026, 12, 15, 14),
                    ),
                    AIUsageLog(
                        trace_id="t-rd-curr-2",
                        conversation_id=None,
                        user_id=user_rd.id,
                        username="stat_rd_emp",
                        dept_id=rd.id,
                        dept_name="研发部_统计测试",
                        model_config_id=local_qwen.id,
                        model_code=local_qwen.code,
                        model_name=local_qwen.name,
                        provider_type=local_qwen.provider_type,
                        is_local=True,
                        prompt_tokens=1200,
                        completion_tokens=800,
                        total_tokens=2000,
                        input_price_per_million=Decimal("0.0000"),
                        output_price_per_million=Decimal("0.0000"),
                        currency="CNY",
                        cost_amount=Decimal("0.000000"),
                        latency_ms=550,
                        status="success",
                        created_at=_sh_utc(2026, 12, 16, 15),
                    ),
                    # --- 环比基期 2026-11（仅财务部应付组 USD 1.00 = CNY 7.20；研发部无记录 -> 验证“新增”） ---
                    AIUsageLog(
                        trace_id="t-ap-mom-1",
                        conversation_id=None,
                        user_id=user_ap.id,
                        username="stat_ap_emp",
                        dept_id=ap.id,
                        dept_name="应付组_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=1000,
                        completion_tokens=500,
                        total_tokens=1500,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("1.000000"),
                        latency_ms=310,
                        status="success",
                        created_at=_sh_utc(2026, 11, 10, 10),
                    ),
                    # --- 同比基期 2025-12（研发部 USD 5.00 = CNY 36.00；财务部无记录 -> 验证同比“新增”） ---
                    AIUsageLog(
                        trace_id="t-rd-yoy-1",
                        conversation_id=None,
                        user_id=user_rd.id,
                        username="stat_rd_emp",
                        dept_id=rd.id,
                        dept_name="研发部_统计测试",
                        model_config_id=gemini.id,
                        model_code=gemini.code,
                        model_name=gemini.name,
                        provider_type=gemini.provider_type,
                        is_local=False,
                        prompt_tokens=2000,
                        completion_tokens=1000,
                        total_tokens=3000,
                        input_price_per_million=Decimal("1.0000"),
                        output_price_per_million=Decimal("2.0000"),
                        currency="USD",
                        cost_amount=Decimal("5.000000"),
                        latency_ms=400,
                        status="success",
                        created_at=_sh_utc(2025, 12, 15, 10),
                    ),
                ]
                session.add_all(logs)
                await session.commit()
                invalidate_permission_cache()
                return {
                    "fin_id": fin.id,
                    "ap_id": ap.id,
                    "ar_id": ar.id,
                    "rd_id": rd.id,
                    "normal_uid": user_normal.id,
                    "fin_mgr_uid": user_fin_mgr.id,
                    "ap_uid": user_ap.id,
                    "conv_id": conv.id,
                    "gemini_id": gemini.id,
                }

        cls.ids = asyncio.run(_setup())

        for uid, pwd in [
            (cls.ids["normal_uid"], "NormalPass!2026"),
            (cls.ids["fin_mgr_uid"], "MgrPass!2026"),
        ]:
            resp = cls.client.post(
                "/api/v1/user/reset_password",
                json={"user_id": uid, "new_password": pwd},
                headers=cls.admin_headers,
            )
            assert resp.status_code == 200, resp.text

        cls.normal_headers = {"token": cls._login("stat_normal", "NormalPass!2026")}
        cls.fin_mgr_headers = {"token": cls._login("stat_fin_mgr", "MgrPass!2026")}

    def test_01_normal_user_forbidden_all_endpoints(self) -> None:
        endpoints = [
            "/api/v1/ai-analytics/overview",
            "/api/v1/ai-analytics/trend",
            "/api/v1/ai-analytics/departments",
            "/api/v1/ai-analytics/users",
            "/api/v1/ai-analytics/models",
            "/api/v1/ai-analytics/export",
        ]
        for path in endpoints:
            resp = self.client.get(path, headers=self.normal_headers)
            self.assertEqual(resp.status_code, 403, f"{path} 应拒绝普通用户，实际 {resp.status_code}: {resp.text}")

    def test_02_manager_dept_and_children_data_scope_and_drilldown(self) -> None:
        params = {"start_date": "2026-12-01", "end_date": "2026-12-31", "currency": "CNY"}

        # 主管概览：财务部(7.20) + 应付组(14.40) + 应收组(3.60) = 25.20 CNY，4 次调用
        ov_resp = self.client.get("/api/v1/ai-analytics/overview", params=params, headers=self.fin_mgr_headers)
        self.assertEqual(ov_resp.status_code, 200, ov_resp.text)
        ov = ov_resp.json()["data"]
        self.assertTrue(ov["period"]["is_full_month"])
        self.assertEqual(ov["period"]["mom_start_date"], "2026-11-01")
        self.assertEqual(ov["period"]["yoy_start_date"], "2025-12-01")
        self.assertAlmostEqual(ov["total_cost"]["current"], 25.20, places=6)
        self.assertEqual(ov["total_calls"]["current"], 4.0)
        self.assertAlmostEqual(ov["total_cost"]["mom_prev"], 7.20, places=6)
        self.assertAlmostEqual(ov["total_cost"]["mom_rate"], 250.0, places=2)
        # 财务部去年同月 0 -> 同比新增 (rate=None, yoy_is_new=True)
        self.assertIsNone(ov["total_cost"]["yoy_rate"])
        self.assertTrue(ov["total_cost"]["yoy_is_new"])
        self.assertEqual(ov["top_cost_dept"]["dept_id"], self.ids["fin_id"])

        # 顶层部门排行仅包含财务部（不泄漏研发部）
        dept_resp = self.client.get("/api/v1/ai-analytics/departments", params=params, headers=self.fin_mgr_headers)
        self.assertEqual(dept_resp.status_code, 200, dept_resp.text)
        items = dept_resp.json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["dept_id"], self.ids["fin_id"])
        self.assertTrue(items[0]["has_children"])
        self.assertAlmostEqual(items[0]["cost"], 25.20, places=6)

        # 下钻财务部 -> 应付组(14.40) + 财务部本级直属(7.20) + 应收组(3.60) = 25.20
        drill_resp = self.client.get(
            "/api/v1/ai-analytics/departments",
            params={**params, "parent_dept_id": self.ids["fin_id"]},
            headers=self.fin_mgr_headers,
        )
        self.assertEqual(drill_resp.status_code, 200, drill_resp.text)
        drill_items = drill_resp.json()["data"]["items"]
        self.assertEqual(len(drill_items), 3)
        self.assertAlmostEqual(sum(i["cost"] for i in drill_items), 25.20, places=6)
        self.assertEqual(drill_items[0]["dept_id"], self.ids["ap_id"])
        direct_item = next(i for i in drill_items if i["is_direct"])
        self.assertEqual(direct_item["dept_id"], self.ids["fin_id"])
        self.assertAlmostEqual(direct_item["cost"], 7.20, places=6)

        # 尝试越权下钻研发部 -> 返回空列表（严禁泄漏）
        rd_drill = self.client.get(
            "/api/v1/ai-analytics/departments",
            params={**params, "parent_dept_id": self.ids["rd_id"]},
            headers=self.fin_mgr_headers,
        )
        self.assertEqual(rd_drill.status_code, 200, rd_drill.text)
        self.assertEqual(rd_drill.json()["data"]["items"], [])

        # 个人明细不含研发部员工，且 stat_ap_emp 的 3 次调用计为 2 轮对话（t-ap-curr-1 去重 + t-ar-curr-1）
        usr_resp = self.client.get("/api/v1/ai-analytics/users", params=params, headers=self.fin_mgr_headers)
        self.assertEqual(usr_resp.status_code, 200, usr_resp.text)
        usr_data = usr_resp.json()
        self.assertEqual(usr_data["total"], 2)
        usernames = {u["username"] for u in usr_data["data"]}
        self.assertEqual(usernames, {"stat_fin_mgr", "stat_ap_emp"})
        ap_row = next(u for u in usr_data["data"] if u["username"] == "stat_ap_emp")
        self.assertEqual(ap_row["calls"], 3)
        self.assertEqual(ap_row["conversation_turns"], 2)

    def test_03_superuser_currency_conversion_models_trend_and_csv_export(self) -> None:
        # 全量 CNY：财务辖区 25.20 + 研发部 72.00 + 本地 0.00 = 97.20 CNY
        params_cny = {"start_date": "2026-12-01", "end_date": "2026-12-31", "currency": "CNY"}
        ov_cny = self.client.get("/api/v1/ai-analytics/overview", params=params_cny, headers=self.admin_headers).json()[
            "data"
        ]
        self.assertAlmostEqual(ov_cny["total_cost"]["current"], 97.20, places=6)
        self.assertEqual(ov_cny["total_calls"]["current"], 6.0)
        self.assertEqual(ov_cny["top_cost_dept"]["dept_id"], self.ids["rd_id"])
        # 研发部 2026-11 无记录 -> 环比新增
        self.assertIsNone(ov_cny["top_cost_dept"]["mom_rate"])
        self.assertTrue(ov_cny["top_cost_dept"]["mom_is_new"])

        # 全量 USD：97.20 / 7.20 = 13.50 USD
        params_usd = {"start_date": "2026-12-01", "end_date": "2026-12-31", "currency": "USD"}
        ov_usd = self.client.get("/api/v1/ai-analytics/overview", params=params_usd, headers=self.admin_headers).json()[
            "data"
        ]
        self.assertAlmostEqual(ov_usd["total_cost"]["current"], 13.50, places=6)

        # 模型占比：区分外部付费 vs 本地免费
        mdl_resp = self.client.get("/api/v1/ai-analytics/models", params=params_cny, headers=self.admin_headers)
        self.assertEqual(mdl_resp.status_code, 200, mdl_resp.text)
        mdl = mdl_resp.json()["data"]
        self.assertAlmostEqual(mdl["paid_cost"], 97.20, places=6)
        self.assertEqual(mdl["paid_calls"], 5)
        self.assertEqual(mdl["local_calls"], 1)
        self.assertEqual(len(mdl["items"]), 2)

        # 自定义 N 天趋势对齐（2026-12-05 ~ 2026-12-16 共 12 天）
        tr_resp = self.client.get(
            "/api/v1/ai-analytics/trend",
            params={
                "start_date": "2026-12-05",
                "end_date": "2026-12-16",
                "granularity": "day",
                "metric": "cost",
                "currency": "CNY",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(tr_resp.status_code, 200, tr_resp.text)
        tr = tr_resp.json()["data"]
        self.assertEqual(len(tr["labels"]), 12)
        self.assertEqual(len(tr["current_series"]), 12)
        self.assertEqual(len(tr["mom_series"]), 12)
        self.assertEqual(len(tr["yoy_series"]), 12)
        self.assertAlmostEqual(sum(tr["current_series"]), 97.20, places=6)
        # 2025-12-15 对齐到本期第 11 桶（index=10），金额 USD 5.00 = 36.00 CNY
        idx_1215 = tr["labels"].index("2026-12-15")
        self.assertAlmostEqual(tr["yoy_series"][idx_1215], 36.00, places=6)

        # CSV 导出（UTF-8-SIG + 包含部门汇总与个人明细）
        exp_resp = self.client.get("/api/v1/ai-analytics/export", params=params_cny, headers=self.admin_headers)
        self.assertEqual(exp_resp.status_code, 200, exp_resp.text)
        self.assertIn("text/csv", exp_resp.headers["content-type"])
        self.assertTrue(exp_resp.content.startswith(b"\xef\xbb\xbf"))
        decoded = exp_resp.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(decoded)))
        flat_text = "\n".join(",".join(r) for r in rows)
        self.assertIn("一、部门统计汇总", flat_text)
        self.assertIn("二、个人调用明细统计", flat_text)
        self.assertIn("研发部_统计测试", flat_text)
        self.assertIn("stat_rd_emp", flat_text)

    def test_04_snapshot_immutability_after_transfer_reprice_and_delete_conversation(self) -> None:
        # 模拟：1. 员工调岗（应付组 -> 研发部）；2. 模型单价暴涨 100 倍；3. 软删除会话
        async def _mutate() -> None:
            async with database.AsyncSessionLocal() as session:
                user_ap = await session.scalar(select(User).where(User.id == self.ids["ap_uid"]))
                assert user_ap is not None
                user_ap.dept_id = self.ids["rd_id"]

                gemini = await session.scalar(select(AIModelConfig).where(AIModelConfig.id == self.ids["gemini_id"]))
                assert gemini is not None
                gemini.input_price_per_million = Decimal("100.0000")
                gemini.output_price_per_million = Decimal("200.0000")

                conv = await session.scalar(select(AIConversation).where(AIConversation.id == self.ids["conv_id"]))
                assert conv is not None
                conv.deleted_at = datetime.now(timezone.utc)
                await session.commit()

        asyncio.run(_mutate())

        params = {"start_date": "2026-12-01", "end_date": "2026-12-31", "currency": "CNY"}
        # 财务主管看到的金额必须丝毫未变（仍为 25.20 CNY / 4 次调用）
        ov = self.client.get("/api/v1/ai-analytics/overview", params=params, headers=self.fin_mgr_headers).json()[
            "data"
        ]
        self.assertAlmostEqual(ov["total_cost"]["current"], 25.20, places=6)
        self.assertEqual(ov["total_calls"]["current"], 4.0)

        # 财务部下钻应付组金额仍为 14.40 CNY
        drill = self.client.get(
            "/api/v1/ai-analytics/departments",
            params={**params, "parent_dept_id": self.ids["fin_id"]},
            headers=self.fin_mgr_headers,
        ).json()["data"]["items"]
        ap_item = next(i for i in drill if i["dept_id"] == self.ids["ap_id"])
        self.assertAlmostEqual(ap_item["cost"], 14.40, places=6)
