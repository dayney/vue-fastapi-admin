from enum import StrEnum
from typing import Optional

from pydantic import BaseModel, Field


class AnalyticsGranularity(StrEnum):
    """趋势统计时间粒度。"""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class AnalyticsMetric(StrEnum):
    """趋势统计指标维度。"""

    COST = "cost"
    CALLS = "calls"
    TOKENS = "tokens"


class AnalyticsSortBy(StrEnum):
    """排行排序指标维度。"""

    COST = "cost"
    CALLS = "calls"
    TOKENS = "tokens"


class AnalyticsCurrency(StrEnum):
    """统计报表展示币种。"""

    CNY = "CNY"
    USD = "USD"


class AnalyticsPeriodMeta(BaseModel):
    """统计周期及多币种折算元信息。"""

    start_date: str = Field(..., description="本期开始日期(YYYY-MM-DD)")
    end_date: str = Field(..., description="本期结束日期(YYYY-MM-DD)")
    mom_start_date: str = Field(..., description="环比对比开始日期(YYYY-MM-DD)")
    mom_end_date: str = Field(..., description="环比对比结束日期(YYYY-MM-DD)")
    yoy_start_date: str = Field(..., description="同比对比开始日期(YYYY-MM-DD)")
    yoy_end_date: str = Field(..., description="同比对比结束日期(YYYY-MM-DD)")
    currency: AnalyticsCurrency = Field(..., description="展示币种")
    usd_to_cny_rate: float = Field(..., description="USD 折算 CNY 参考汇率")
    is_full_month: bool = Field(..., description="是否为完整自然月区间")


class AnalyticsMetricCard(BaseModel):
    """KPI 核心指标卡片（含同比 YoY / 环比 MoM 与除零安全标识）。"""

    current: float = Field(..., description="本期数值")
    mom_prev: float = Field(..., description="环比基期数值")
    mom_rate: float | None = Field(None, description="环比增幅百分比（基期为 0 且本期 > 0 时为 null）")
    mom_is_new: bool = Field(False, description="环比是否新增（基期为 0 且本期 > 0）")
    yoy_prev: float = Field(..., description="同比基期数值")
    yoy_rate: float | None = Field(None, description="同比增幅百分比（基期为 0 且本期 > 0 时为 null）")
    yoy_is_new: bool = Field(False, description="同比是否新增（基期为 0 且本期 > 0）")
    is_new: bool = Field(False, description="本期相较环比基期是否为新增")


class AnalyticsDeptHighlight(BaseModel):
    """Top1 部门高亮指标卡片。"""

    dept_id: Optional[int] = Field(None, description="部门 ID（未分配部门时为 null）")
    dept_name: str = Field(..., description="部门名称")
    value: float = Field(..., description="高亮主指标数值（开销或调用次数）")
    calls: int = Field(..., description="调用次数")
    cost: float = Field(..., description="费用金额")
    tokens: int = Field(..., description="总 Token 数")
    mom_prev: float = Field(..., description="环比基期数值")
    mom_rate: float | None = Field(None, description="环比增幅百分比")
    mom_is_new: bool = Field(False, description="环比是否新增")
    yoy_prev: float = Field(..., description="同比基期数值")
    yoy_rate: float | None = Field(None, description="同比增幅百分比")
    yoy_is_new: bool = Field(False, description="同比是否新增")
    is_new: bool = Field(False, description="本期相较环比基期是否为新增")


class AnalyticsOverviewOut(BaseModel):
    """AI 用量与开销概览指标响应。"""

    period: AnalyticsPeriodMeta = Field(..., description="统计周期与币种元信息")
    total_cost: AnalyticsMetricCard = Field(..., description="总开销金额")
    total_calls: AnalyticsMetricCard = Field(..., description="总调用次数")
    total_tokens: AnalyticsMetricCard = Field(..., description="总 Token 消耗")
    active_users: AnalyticsMetricCard = Field(..., description="活跃调用人数")
    top_cost_dept: Optional[AnalyticsDeptHighlight] = Field(None, description="开销最高部门 Top1")
    top_calls_dept: Optional[AnalyticsDeptHighlight] = Field(None, description="调用次数最高部门 Top1")


class AnalyticsTrendPoint(BaseModel):
    """趋势图单个时间桶数据点。"""

    label: str = Field(..., description="横轴展示标签")
    date: str = Field(..., description="桶起始自然日(YYYY-MM-DD)")
    current: float = Field(..., description="本期数值")
    mom: float = Field(..., description="环比基期数值")
    yoy: float = Field(..., description="同比去年同期数值")
    mom_rate: float | None = Field(None, description="环比增幅百分比")
    mom_is_new: bool = Field(False, description="环比是否新增")
    yoy_rate: float | None = Field(None, description="同比增幅百分比")
    yoy_is_new: bool = Field(False, description="同比是否新增")


class AnalyticsTrendOut(BaseModel):
    """同比/环比趋势序列响应。"""

    period: AnalyticsPeriodMeta = Field(..., description="统计周期与币种元信息")
    granularity: AnalyticsGranularity = Field(..., description="时间粒度")
    metric: AnalyticsMetric = Field(..., description="统计指标")
    labels: list[str] = Field(..., description="横轴标签序列")
    current_series: list[float] = Field(..., description="本期数值序列")
    mom_series: list[float] = Field(..., description="环比基期数值序列")
    yoy_series: list[float] = Field(..., description="同比去年同期数值序列")
    points: list[AnalyticsTrendPoint] = Field(..., description="对齐后的明细数据点")


class DeptRankItem(BaseModel):
    """部门开销与调用排行条目。"""

    dept_id: Optional[int] = Field(None, description="部门 ID（未分配部门或本级直属）")
    dept_name: str = Field(..., description="部门名称")
    parent_id: Optional[int] = Field(None, description="父部门 ID")
    is_direct: bool = Field(False, description="是否为当前下钻父部门的本级直属调用汇总")
    has_children: bool = Field(False, description="是否存在可下钻的子部门")
    calls: int = Field(..., description="调用次数")
    prompt_tokens: int = Field(..., description="输入 Token 数")
    completion_tokens: int = Field(..., description="输出 Token 数")
    total_tokens: int = Field(..., description="总 Token 数")
    cost: float = Field(..., description="折算后费用金额")
    share_rate: float = Field(..., description="当前排序指标占比百分比(0-100)")
    mom_prev: float = Field(..., description="环比基期数值（对应当前 sort_by 指标）")
    mom_rate: float | None = Field(None, description="环比增幅百分比")
    mom_is_new: bool = Field(False, description="环比是否新增")
    yoy_prev: float = Field(..., description="同比基期数值（对应当前 sort_by 指标）")
    yoy_rate: float | None = Field(None, description="同比增幅百分比")
    yoy_is_new: bool = Field(False, description="同比是否新增")
    is_new: bool = Field(False, description="本期相较环比基期是否为新增")


class DeptRankOut(BaseModel):
    """部门排行列表响应。"""

    period: AnalyticsPeriodMeta = Field(..., description="统计周期与币种元信息")
    parent_dept_id: Optional[int] = Field(None, description="当前下钻父部门 ID")
    include_children: bool = Field(..., description="是否归集子部门")
    sort_by: AnalyticsSortBy = Field(..., description="排序指标")
    items: list[DeptRankItem] = Field(..., description="部门排行明细")


class UserRankItem(BaseModel):
    """个人调用统计排行条目（部门与用户名均取调用快照）。"""

    user_id: int = Field(..., description="用户 ID")
    username: str = Field(..., description="调用快照用户名")
    dept_id: Optional[int] = Field(None, description="最新调用快照部门 ID")
    dept_name: str = Field(..., description="最新调用快照部门名称")
    calls: int = Field(..., description="上游 LLM 调用次数")
    conversation_turns: int = Field(..., description="对话轮次（按去重 trace_id 统计）")
    prompt_tokens: int = Field(..., description="输入 Token 数")
    completion_tokens: int = Field(..., description="输出 Token 数")
    total_tokens: int = Field(..., description="总 Token 数")
    cost: float = Field(..., description="折算后费用金额")
    mom_prev: float = Field(..., description="环比基期费用金额")
    mom_rate: float | None = Field(None, description="费用环比增幅百分比")
    mom_is_new: bool = Field(False, description="费用环比是否新增")
    yoy_prev: float = Field(..., description="同比基期费用金额")
    yoy_rate: float | None = Field(None, description="费用同比增幅百分比")
    yoy_is_new: bool = Field(False, description="费用同比是否新增")
    is_new: bool = Field(False, description="本期相较环比基期是否为新增")
    top_model_code: str = Field(..., description="最常用模型编码")
    top_model_name: str = Field(..., description="最常用模型名称")


class ModelShareItem(BaseModel):
    """模型/供应商费用与调用占比条目。"""

    model_code: str = Field(..., description="模型编码快照")
    model_name: str = Field(..., description="模型展示名快照")
    provider_type: str = Field(..., description="供应商类型快照")
    is_local: bool = Field(..., description="是否本地部署免费模型")
    calls: int = Field(..., description="调用次数")
    prompt_tokens: int = Field(..., description="输入 Token 数")
    completion_tokens: int = Field(..., description="输出 Token 数")
    total_tokens: int = Field(..., description="总 Token 数")
    cost: float = Field(..., description="折算后费用金额")
    cost_share_rate: float = Field(..., description="费用占比百分比(0-100)")
    calls_share_rate: float = Field(..., description="调用次数占比百分比(0-100)")
    tokens_share_rate: float = Field(..., description="Token 占比百分比(0-100)")


class ModelShareOut(BaseModel):
    """模型/供应商占比汇总响应。"""

    period: AnalyticsPeriodMeta = Field(..., description="统计周期与币种元信息")
    total_cost: float = Field(..., description="总费用金额")
    total_calls: int = Field(..., description="总调用次数")
    total_tokens: int = Field(..., description="总 Token 数")
    paid_cost: float = Field(..., description="外部付费模型总费用")
    paid_calls: int = Field(..., description="外部付费模型总调用次数")
    local_calls: int = Field(..., description="本地免费模型总调用次数")
    items: list[ModelShareItem] = Field(..., description="模型占比明细")
