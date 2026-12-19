import calendar
import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import Numeric, case, cast, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.config import get_config_value
from app.core.data_scope import build_data_scope_filter, resolve_data_scope
from app.core.exceptions import NotFoundError
from app.models.admin import Dept, DeptClosure, User
from app.models.agent import AIUsageLog
from app.schemas.ai_analytics import (
    AnalyticsCurrency,
    AnalyticsDeptHighlight,
    AnalyticsGranularity,
    AnalyticsMetric,
    AnalyticsMetricCard,
    AnalyticsOverviewOut,
    AnalyticsPeriodMeta,
    AnalyticsSortBy,
    AnalyticsTrendOut,
    AnalyticsTrendPoint,
    DeptRankItem,
    DeptRankOut,
    ModelShareItem,
    ModelShareOut,
    UserRankItem,
)

# 应用报表展示时区：按自然日边界切分后统一转为 UTC 查询 created_at
_DISPLAY_TZ = ZoneInfo("Asia/Shanghai")
_DISPLAY_TZ_NAME = "Asia/Shanghai"
_MAX_SPAN_DAYS = 366
_DEFAULT_RANGE_DAYS = 30
_COST_QUANT = Decimal("0.000001")
_RATE_QUANT = Decimal("0.01")
_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class DateWindow:
    """自然日闭区间及对应的 UTC 左闭右开查询边界。"""

    start: date
    end: date

    @property
    def start_utc(self) -> datetime:
        return datetime.combine(self.start, time.min, tzinfo=_DISPLAY_TZ).astimezone(timezone.utc)

    @property
    def end_utc_exclusive(self) -> datetime:
        return datetime.combine(self.end + timedelta(days=1), time.min, tzinfo=_DISPLAY_TZ).astimezone(timezone.utc)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True, slots=True)
class ResolvedPeriods:
    """对齐后的本期、环比基期与同比基期窗口。"""

    current: DateWindow
    mom: DateWindow
    yoy: DateWindow
    is_full_month: bool
    currency: AnalyticsCurrency
    usd_to_cny_rate: Decimal

    def to_meta(self) -> AnalyticsPeriodMeta:
        return AnalyticsPeriodMeta(
            start_date=self.current.start.isoformat(),
            end_date=self.current.end.isoformat(),
            mom_start_date=self.mom.start.isoformat(),
            mom_end_date=self.mom.end.isoformat(),
            yoy_start_date=self.yoy.start.isoformat(),
            yoy_end_date=self.yoy.end.isoformat(),
            currency=self.currency,
            usd_to_cny_rate=float(self.usd_to_cny_rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            is_full_month=self.is_full_month,
        )


@dataclass(slots=True)
class _AggTotals:
    """内部精确聚合累加器。"""

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost: Decimal = _ZERO

    def add(self, calls: int, prompt: int, completion: int, total: int, cost: Decimal) -> None:
        self.calls += calls
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.total_tokens += total
        self.cost += cost


def _round_cost(val: Decimal) -> float:
    return float(val.quantize(_COST_QUANT, rounding=ROUND_HALF_UP))


def _round_share(part: Decimal | int, total: Decimal | int) -> float:
    total_d = Decimal(str(total))
    if total_d <= 0:
        return 0.0
    part_d = Decimal(str(part))
    return float((part_d / total_d * _HUNDRED).quantize(_RATE_QUANT, rounding=ROUND_HALF_UP))


def calc_growth(current: Decimal | int | float, prev: Decimal | int | float) -> tuple[float | None, bool]:
    """
    除零安全同比/环比增幅计算：
    - prev == 0 且 current > 0 -> (None, True)（新增）
    - prev == 0 且 current == 0 -> (0.0, False)
    - prev > 0 -> round((current - prev) / prev * 100, 2)
    """
    curr_d = Decimal(str(current))
    prev_d = Decimal(str(prev))
    if prev_d == 0:
        if curr_d > 0:
            return None, True
        return 0.0, False
    rate = ((curr_d - prev_d) / prev_d * _HUNDRED).quantize(_RATE_QUANT, rounding=ROUND_HALF_UP)
    return float(rate), False


def _shift_year_safe(d: date, years: int) -> date:
    target_year = d.year + years
    last_day = calendar.monthrange(target_year, d.month)[1]
    return date(target_year, d.month, min(d.day, last_day))


def _is_full_natural_month(start: date, end: date) -> bool:
    if start.year != end.year or start.month != end.month or start.day != 1:
        return False
    return end.day == calendar.monthrange(start.year, start.month)[1]


def _previous_month_window(start: date) -> DateWindow:
    if start.month == 1:
        prev_year, prev_month = start.year - 1, 12
    else:
        prev_year, prev_month = start.year, start.month - 1
    last_day = calendar.monthrange(prev_year, prev_month)[1]
    return DateWindow(start=date(prev_year, prev_month, 1), end=date(prev_year, prev_month, last_day))


def _yoy_month_window(start: date) -> DateWindow:
    target_year = start.year - 1
    last_day = calendar.monthrange(target_year, start.month)[1]
    return DateWindow(start=date(target_year, start.month, 1), end=date(target_year, start.month, last_day))


async def get_usd_to_cny_rate(session: AsyncSession) -> Decimal:
    """读取并校验系统参数 ai.usd_to_cny_rate（Fail-Fast：缺失或非法直接抛错）。"""
    try:
        raw = await get_config_value(session, "ai.usd_to_cny_rate")
    except NotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    try:
        rate = Decimal(str(raw))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"系统参数 ai.usd_to_cny_rate 格式非法: {raw}") from exc

    if rate <= 0:
        raise HTTPException(status_code=500, detail=f"系统参数 ai.usd_to_cny_rate 必须大于 0，当前值: {rate}")
    return rate


async def resolve_periods(
    session: AsyncSession,
    *,
    start_date: Optional[date],
    end_date: Optional[date],
    currency: AnalyticsCurrency,
) -> ResolvedPeriods:
    """解析并对齐本期、环比基期与同比基期窗口，同时读取参考汇率。"""
    today_local = datetime.now(_DISPLAY_TZ).date()
    resolved_end = end_date or today_local
    resolved_start = start_date or (resolved_end - timedelta(days=_DEFAULT_RANGE_DAYS - 1))

    if resolved_start > resolved_end:
        raise HTTPException(status_code=400, detail="开始日期不能大于结束日期")

    span_days = (resolved_end - resolved_start).days + 1
    if span_days > _MAX_SPAN_DAYS:
        raise HTTPException(status_code=400, detail=f"单次统计时间跨度不能超过 {_MAX_SPAN_DAYS} 天")

    current_win = DateWindow(start=resolved_start, end=resolved_end)
    full_month = _is_full_natural_month(resolved_start, resolved_end)
    if full_month:
        mom_win = _previous_month_window(resolved_start)
        yoy_win = _yoy_month_window(resolved_start)
    else:
        mom_end = resolved_start - timedelta(days=1)
        mom_start = mom_end - timedelta(days=span_days - 1)
        mom_win = DateWindow(start=mom_start, end=mom_end)
        yoy_win = DateWindow(
            start=_shift_year_safe(resolved_start, -1),
            end=_shift_year_safe(resolved_end, -1),
        )

    rate = await get_usd_to_cny_rate(session)
    return ResolvedPeriods(
        current=current_win,
        mom=mom_win,
        yoy=yoy_win,
        is_full_month=full_month,
        currency=currency,
        usd_to_cny_rate=rate,
    )


def _converted_cost_expr(currency: AnalyticsCurrency, rate: Decimal) -> Any:
    """构造 SQL 层精确 Decimal 多币种折算表达式。"""
    cost_num = cast(AIUsageLog.cost_amount, Numeric(24, 10))
    if currency == AnalyticsCurrency.CNY:
        return case(
            (AIUsageLog.currency == "USD", cost_num * rate),
            (AIUsageLog.currency == "CNY", cost_num),
            else_=literal(_ZERO, type_=Numeric(24, 10)),
        )
    return case(
        (AIUsageLog.currency == "USD", cost_num),
        (AIUsageLog.currency == "CNY", cost_num / rate),
        else_=literal(_ZERO, type_=Numeric(24, 10)),
    )


def _window_clause(window: DateWindow) -> list[Any]:
    return [
        AIUsageLog.created_at >= window.start_utc,
        AIUsageLog.created_at < window.end_utc_exclusive,
    ]


async def _build_common_filters(
    session: AsyncSession,
    current_user: User,
    *,
    dept_id: Optional[int],
    include_children: bool,
    model_code: Optional[str],
) -> list[Any]:
    """构建公共过滤条件（强制叠加数据权限隔离 + 部门闭包过滤 + 模型编码筛选）。"""
    filters: list[Any] = await build_data_scope_filter(
        session,
        current_user,
        dept_col=AIUsageLog.dept_id,
        user_col=AIUsageLog.user_id,
    )

    if dept_id is not None:
        if include_children:
            descendants = list(
                (await session.scalars(select(DeptClosure.descendant).where(DeptClosure.ancestor == dept_id))).all()
            )
            target_dept_ids = sorted({int(d) for d in descendants} | {int(dept_id)})
            filters.append(AIUsageLog.dept_id.in_(target_dept_ids))
        else:
            filters.append(AIUsageLog.dept_id == dept_id)

    if model_code:
        cleaned_code = model_code.strip()
        if cleaned_code:
            filters.append(AIUsageLog.model_code == cleaned_code)

    return filters


def _build_metric_card(
    current: Decimal | int, mom_prev: Decimal | int, yoy_prev: Decimal | int, *, is_cost: bool
) -> AnalyticsMetricCard:
    mom_rate, mom_is_new = calc_growth(current, mom_prev)
    yoy_rate, yoy_is_new = calc_growth(current, yoy_prev)
    if is_cost:
        curr_val = _round_cost(Decimal(str(current)))
        mom_val = _round_cost(Decimal(str(mom_prev)))
        yoy_val = _round_cost(Decimal(str(yoy_prev)))
    else:
        curr_val = float(current)
        mom_val = float(mom_prev)
        yoy_val = float(yoy_prev)
    return AnalyticsMetricCard(
        current=curr_val,
        mom_prev=mom_val,
        mom_rate=mom_rate,
        mom_is_new=mom_is_new,
        yoy_prev=yoy_val,
        yoy_rate=yoy_rate,
        yoy_is_new=yoy_is_new,
        is_new=mom_is_new,
    )


async def _query_window_summary(
    session: AsyncSession,
    window: DateWindow,
    common_filters: list[Any],
    cost_expr: Any,
) -> tuple[Decimal, int, int, int]:
    """查询单时间窗口的 (总费用, 总调用次数, 总 Token, 活跃人数)。"""
    stmt = select(
        func.coalesce(func.sum(cost_expr), 0),
        func.count(AIUsageLog.id),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
        func.count(func.distinct(AIUsageLog.user_id)),
    ).where(*common_filters, *_window_clause(window))
    row = (await session.execute(stmt)).one()
    return Decimal(str(row[0])), int(row[1]), int(row[2]), int(row[3])


async def _query_raw_dept_stats(
    session: AsyncSession,
    window: DateWindow,
    common_filters: list[Any],
    cost_expr: Any,
) -> list[tuple[Optional[int], str, int, int, int, int, Decimal]]:
    """
    查询时间窗口内按历史快照 dept_id 分组的原始聚合结果。
    绝不 JOIN user 表，确保员工调岗/删除会话不影响历史账单。
    """
    stmt = (
        select(
            AIUsageLog.dept_id,
            func.coalesce(func.max(AIUsageLog.dept_name), ""),
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.prompt_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.completion_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
            func.coalesce(func.sum(cost_expr), 0),
        )
        .where(*common_filters, *_window_clause(window))
        .group_by(AIUsageLog.dept_id)
    )
    rows = (await session.execute(stmt)).all()
    return [
        (
            int(r[0]) if r[0] is not None else None,
            str(r[1] or ""),
            int(r[2]),
            int(r[3]),
            int(r[4]),
            int(r[5]),
            Decimal(str(r[6])),
        )
        for r in rows
    ]


async def _load_dept_topology(
    session: AsyncSession,
) -> tuple[dict[int, Dept], dict[int, list[int]], dict[int, set[int]]]:
    """加载部门元数据、直接子部门列表及 DeptClosure 祖先->后代映射。"""
    depts = list((await session.scalars(select(Dept).where(Dept.deleted_at.is_(None)))).all())
    dept_map: dict[int, Dept] = {int(d.id): d for d in depts}
    children_map: dict[int, list[int]] = defaultdict(list)
    for d in depts:
        children_map[int(d.parent_id)].append(int(d.id))

    closure_rows = (await session.execute(select(DeptClosure.ancestor, DeptClosure.descendant))).all()
    descendants_map: dict[int, set[int]] = defaultdict(set)
    for anc, desc in closure_rows:
        descendants_map[int(anc)].add(int(desc))
    for did in dept_map:
        descendants_map[did].add(did)

    return dept_map, children_map, descendants_map


def _metric_value_from_totals(totals: _AggTotals, sort_by: AnalyticsSortBy) -> Decimal:
    if sort_by == AnalyticsSortBy.COST:
        return totals.cost
    if sort_by == AnalyticsSortBy.CALLS:
        return Decimal(totals.calls)
    return Decimal(totals.total_tokens)


def _format_metric_value(val: Decimal, sort_by: AnalyticsSortBy) -> float:
    if sort_by == AnalyticsSortBy.COST:
        return _round_cost(val)
    return float(int(val))


def _resolve_root_display_depts(
    dept_map: dict[int, Dept],
    *,
    is_all: bool,
    accessible_dept_ids: set[int],
    filter_dept_id: Optional[int],
) -> list[int]:
    """确定未传 parent_dept_id 时需要展示的顶层归集部门 ID 列表。"""
    if filter_dept_id is not None and filter_dept_id in dept_map:
        return [filter_dept_id]
    if is_all:
        return sorted([did for did, d in dept_map.items() if d.parent_id == 0])
    # 受限数据权限（如部门主管 DEPT_AND_CHILD）：展示权限内最高层部门（父部门不在权限集合内）
    return sorted(
        [did for did in accessible_dept_ids if did in dept_map and dept_map[did].parent_id not in accessible_dept_ids]
    )


def _aggregate_dept_buckets(
    raw_rows: list[tuple[Optional[int], str, int, int, int, int, Decimal]],
    *,
    target_bucket_ids: list[int],
    descendants_map: dict[int, set[int]],
    include_children: bool,
    parent_dept_id: Optional[int],
) -> tuple[dict[tuple[Optional[int], bool], _AggTotals], dict[tuple[Optional[int], bool], str]]:
    """
    将原始 dept_id 快照统计归集到目标展示桶中。
    返回 (totals_map, snapshot_name_map)，键为 (dept_id, is_direct)。
    """
    totals_map: dict[tuple[Optional[int], bool], _AggTotals] = defaultdict(_AggTotals)
    name_map: dict[tuple[Optional[int], bool], str] = {}

    if not include_children:
        for dept_id, snap_name, calls, p_tok, c_tok, t_tok, cost in raw_rows:
            key = (dept_id, False)
            totals_map[key].add(calls, p_tok, c_tok, t_tok, cost)
            if snap_name:
                name_map[key] = snap_name
        return totals_map, name_map

    # 构建后代 -> 目标展示桶的反向查找（单父树结构下无歧义）
    desc_to_bucket: dict[int, int] = {}
    for bucket_id in target_bucket_ids:
        for desc_id in descendants_map.get(bucket_id, {bucket_id}):
            desc_to_bucket[desc_id] = bucket_id

    for dept_id, snap_name, calls, p_tok, c_tok, t_tok, cost in raw_rows:
        if dept_id is None:
            key = (None, False)
            totals_map[key].add(calls, p_tok, c_tok, t_tok, cost)
            name_map[key] = "未分配部门"
            continue

        if parent_dept_id is not None and dept_id == parent_dept_id:
            # 下钻父部门时，父部门自身直属调用单独保留，保证子项之和严格等于父级汇总
            key = (dept_id, True)
            totals_map[key].add(calls, p_tok, c_tok, t_tok, cost)
            if snap_name:
                name_map[key] = snap_name
            continue

        bucket_id = desc_to_bucket.get(dept_id)
        if bucket_id is not None:
            key = (bucket_id, False)
            totals_map[key].add(calls, p_tok, c_tok, t_tok, cost)
            # 仅当流水直接属于该桶部门时记录历史快照名（防止下级名覆盖父级名）
            if dept_id == bucket_id and snap_name:
                name_map[key] = snap_name
        else:
            # 历史部门可能已被软删除或不在当前子树中：保留快照名作为独立桶，绝不丢弃账单
            key = (dept_id, False)
            totals_map[key].add(calls, p_tok, c_tok, t_tok, cost)
            if snap_name:
                name_map[key] = snap_name

    return totals_map, name_map


def _build_dept_rank_items(
    *,
    curr_raw: list[tuple[Optional[int], str, int, int, int, int, Decimal]],
    mom_raw: list[tuple[Optional[int], str, int, int, int, int, Decimal]],
    yoy_raw: list[tuple[Optional[int], str, int, int, int, int, Decimal]],
    dept_map: dict[int, Dept],
    children_map: dict[int, list[int]],
    descendants_map: dict[int, set[int]],
    target_bucket_ids: list[int],
    include_children: bool,
    parent_dept_id: Optional[int],
    sort_by: AnalyticsSortBy,
) -> list[DeptRankItem]:
    curr_totals, curr_names = _aggregate_dept_buckets(
        curr_raw,
        target_bucket_ids=target_bucket_ids,
        descendants_map=descendants_map,
        include_children=include_children,
        parent_dept_id=parent_dept_id,
    )
    mom_totals, _ = _aggregate_dept_buckets(
        mom_raw,
        target_bucket_ids=target_bucket_ids,
        descendants_map=descendants_map,
        include_children=include_children,
        parent_dept_id=parent_dept_id,
    )
    yoy_totals, _ = _aggregate_dept_buckets(
        yoy_raw,
        target_bucket_ids=target_bucket_ids,
        descendants_map=descendants_map,
        include_children=include_children,
        parent_dept_id=parent_dept_id,
    )

    grand_total = sum((_metric_value_from_totals(t, sort_by) for t in curr_totals.values()), _ZERO)
    items: list[DeptRankItem] = []

    for key, totals in curr_totals.items():
        did, is_direct = key
        if did is None:
            dept_name = "未分配部门"
            p_id = None
            has_children = False
        else:
            dept_obj = dept_map.get(did)
            snap_name = curr_names.get(key, "")
            base_name = snap_name or (dept_obj.name if dept_obj else f"部门#{did}")
            dept_name = f"{base_name}（本级直属）" if is_direct else base_name
            p_id = dept_obj.parent_id if dept_obj else None
            has_children = (not is_direct) and bool(children_map.get(did))

        mom_t = mom_totals.get(key, _AggTotals())
        yoy_t = yoy_totals.get(key, _AggTotals())

        curr_metric = _metric_value_from_totals(totals, sort_by)
        mom_metric = _metric_value_from_totals(mom_t, sort_by)
        yoy_metric = _metric_value_from_totals(yoy_t, sort_by)

        mom_rate, mom_is_new = calc_growth(curr_metric, mom_metric)
        yoy_rate, yoy_is_new = calc_growth(curr_metric, yoy_metric)

        items.append(
            DeptRankItem(
                dept_id=did,
                dept_name=dept_name,
                parent_id=p_id,
                is_direct=is_direct,
                has_children=has_children,
                calls=totals.calls,
                prompt_tokens=totals.prompt_tokens,
                completion_tokens=totals.completion_tokens,
                total_tokens=totals.total_tokens,
                cost=_round_cost(totals.cost),
                share_rate=_round_share(curr_metric, grand_total),
                mom_prev=_format_metric_value(mom_metric, sort_by),
                mom_rate=mom_rate,
                mom_is_new=mom_is_new,
                yoy_prev=_format_metric_value(yoy_metric, sort_by),
                yoy_rate=yoy_rate,
                yoy_is_new=yoy_is_new,
                is_new=mom_is_new,
            )
        )

    def _sort_key(item: DeptRankItem) -> tuple[float, int, int]:
        if sort_by == AnalyticsSortBy.COST:
            return (item.cost, item.calls, item.total_tokens)
        if sort_by == AnalyticsSortBy.CALLS:
            return (float(item.calls), item.total_tokens, 0)
        return (float(item.total_tokens), item.calls, 0)

    items.sort(key=_sort_key, reverse=True)
    return items


def _to_dept_highlight(item: DeptRankItem, sort_by: AnalyticsSortBy) -> AnalyticsDeptHighlight:
    value = item.cost if sort_by == AnalyticsSortBy.COST else float(item.calls)
    return AnalyticsDeptHighlight(
        dept_id=item.dept_id,
        dept_name=item.dept_name,
        value=value,
        calls=item.calls,
        cost=item.cost,
        tokens=item.total_tokens,
        mom_prev=item.mom_prev,
        mom_rate=item.mom_rate,
        mom_is_new=item.mom_is_new,
        yoy_prev=item.yoy_prev,
        yoy_rate=item.yoy_rate,
        yoy_is_new=item.yoy_is_new,
        is_new=item.is_new,
    )


async def get_overview(
    session: AsyncSession,
    current_user: User,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
) -> AnalyticsOverviewOut:
    """获取 AI 用量与开销概览 KPI 指标卡片及 Top1 部门高亮。"""
    periods = await resolve_periods(session, start_date=start_date, end_date=end_date, currency=currency)
    common_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
    )
    cost_expr = _converted_cost_expr(periods.currency, periods.usd_to_cny_rate)

    curr_cost, curr_calls, curr_tokens, curr_users = await _query_window_summary(
        session, periods.current, common_filters, cost_expr
    )
    mom_cost, mom_calls, mom_tokens, mom_users = await _query_window_summary(
        session, periods.mom, common_filters, cost_expr
    )
    yoy_cost, yoy_calls, yoy_tokens, yoy_users = await _query_window_summary(
        session, periods.yoy, common_filters, cost_expr
    )

    # Top1 部门高亮复用部门排行逻辑（优先按筛选上下文与数据权限计算）
    dept_rank_cost = await get_departments(
        session,
        current_user,
        start_date=periods.current.start,
        end_date=periods.current.end,
        dept_id=dept_id,
        parent_dept_id=None,
        include_children=include_children,
        model_code=model_code,
        sort_by=AnalyticsSortBy.COST,
        currency=currency,
    )
    dept_rank_calls = await get_departments(
        session,
        current_user,
        start_date=periods.current.start,
        end_date=periods.current.end,
        dept_id=dept_id,
        parent_dept_id=None,
        include_children=include_children,
        model_code=model_code,
        sort_by=AnalyticsSortBy.CALLS,
        currency=currency,
    )

    top_cost = _to_dept_highlight(dept_rank_cost.items[0], AnalyticsSortBy.COST) if dept_rank_cost.items else None
    top_calls = _to_dept_highlight(dept_rank_calls.items[0], AnalyticsSortBy.CALLS) if dept_rank_calls.items else None

    return AnalyticsOverviewOut(
        period=periods.to_meta(),
        total_cost=_build_metric_card(curr_cost, mom_cost, yoy_cost, is_cost=True),
        total_calls=_build_metric_card(curr_calls, mom_calls, yoy_calls, is_cost=False),
        total_tokens=_build_metric_card(curr_tokens, mom_tokens, yoy_tokens, is_cost=False),
        active_users=_build_metric_card(curr_users, mom_users, yoy_users, is_cost=False),
        top_cost_dept=top_cost,
        top_calls_dept=top_calls,
    )


async def _query_daily_metric(
    session: AsyncSession,
    window: DateWindow,
    common_filters: list[Any],
    metric: AnalyticsMetric,
    cost_expr: Any,
) -> dict[date, Decimal]:
    """按展示时区自然日聚合指定指标。"""
    day_expr = func.date_trunc("day", func.timezone(_DISPLAY_TZ_NAME, AIUsageLog.created_at))
    if metric == AnalyticsMetric.COST:
        agg_expr = func.coalesce(func.sum(cost_expr), 0)
    elif metric == AnalyticsMetric.CALLS:
        agg_expr = func.count(AIUsageLog.id)
    else:
        agg_expr = func.coalesce(func.sum(AIUsageLog.total_tokens), 0)

    stmt = select(day_expr, agg_expr).where(*common_filters, *_window_clause(window)).group_by(day_expr)
    rows = (await session.execute(stmt)).all()
    result: dict[date, Decimal] = {}
    for day_val, metric_val in rows:
        key_date = day_val.date() if isinstance(day_val, datetime) else day_val
        result[key_date] = Decimal(str(metric_val))
    return result


def _build_buckets(window: DateWindow, granularity: AnalyticsGranularity) -> list[tuple[str, date, date]]:
    """生成时间窗口内的连续桶列表：[(label, bucket_start, bucket_end), ...]。"""
    buckets: list[tuple[str, date, date]] = []
    if granularity == AnalyticsGranularity.DAY:
        cur = window.start
        while cur <= window.end:
            buckets.append((cur.isoformat(), cur, cur))
            cur += timedelta(days=1)
        return buckets

    if granularity == AnalyticsGranularity.WEEK:
        cur = window.start
        while cur <= window.end:
            b_end = min(cur + timedelta(days=6), window.end)
            iso_year, iso_week, _ = cur.isocalendar()
            label = f"{iso_year}-W{iso_week:02d}"
            if buckets and buckets[-1][0] == label:
                label = f"{cur.strftime('%m-%d')}~{b_end.strftime('%m-%d')}"
            buckets.append((label, cur, b_end))
            cur = b_end + timedelta(days=1)
        return buckets

    # month 粒度
    cur_year, cur_month = window.start.year, window.start.month
    while (cur_year, cur_month) <= (window.end.year, window.end.month):
        month_start = date(cur_year, cur_month, 1)
        month_end = date(cur_year, cur_month, calendar.monthrange(cur_year, cur_month)[1])
        b_start = max(month_start, window.start)
        b_end = min(month_end, window.end)
        buckets.append((f"{cur_year}-{cur_month:02d}", b_start, b_end))
        if cur_month == 12:
            cur_year += 1
            cur_month = 1
        else:
            cur_month += 1
    return buckets


def _sum_range(daily_map: dict[date, Decimal], start: date, end: date) -> Decimal:
    total = _ZERO
    cur = start
    while cur <= end:
        total += daily_map.get(cur, _ZERO)
        cur += timedelta(days=1)
    return total


def _align_bucket_value(
    daily_map: dict[date, Decimal],
    base_window: DateWindow,
    current_window: DateWindow,
    bucket_start: date,
    bucket_end: date,
    bucket_index: int,
    granularity: AnalyticsGranularity,
) -> Decimal:
    """将环比/同比期数据精准对齐到本期对应桶索引。"""
    if granularity == AnalyticsGranularity.MONTH:
        base_buckets = _build_buckets(base_window, AnalyticsGranularity.MONTH)
        if bucket_index >= len(base_buckets):
            return _ZERO
        _, bs, be = base_buckets[bucket_index]
        return _sum_range(daily_map, bs, be)

    offset_start = (bucket_start - current_window.start).days
    offset_end = (bucket_end - current_window.start).days
    target_start = base_window.start + timedelta(days=offset_start)
    target_end = min(base_window.start + timedelta(days=offset_end), base_window.end)
    if target_start > base_window.end:
        return _ZERO
    return _sum_range(daily_map, target_start, target_end)


async def get_trend(
    session: AsyncSession,
    current_user: User,
    *,
    granularity: AnalyticsGranularity = AnalyticsGranularity.DAY,
    metric: AnalyticsMetric = AnalyticsMetric.COST,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
) -> AnalyticsTrendOut:
    """获取对齐后的本期 / 环比基期 / 同比去年同期趋势序列。"""
    periods = await resolve_periods(session, start_date=start_date, end_date=end_date, currency=currency)
    common_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
    )
    cost_expr = _converted_cost_expr(periods.currency, periods.usd_to_cny_rate)

    curr_daily = await _query_daily_metric(session, periods.current, common_filters, metric, cost_expr)
    mom_daily = await _query_daily_metric(session, periods.mom, common_filters, metric, cost_expr)
    yoy_daily = await _query_daily_metric(session, periods.yoy, common_filters, metric, cost_expr)

    buckets = _build_buckets(periods.current, granularity)
    labels: list[str] = []
    current_series: list[float] = []
    mom_series: list[float] = []
    yoy_series: list[float] = []
    points: list[AnalyticsTrendPoint] = []

    is_cost = metric == AnalyticsMetric.COST
    for idx, (label, b_start, b_end) in enumerate(buckets):
        curr_val = _sum_range(curr_daily, b_start, b_end)
        mom_val = _align_bucket_value(mom_daily, periods.mom, periods.current, b_start, b_end, idx, granularity)
        yoy_val = _align_bucket_value(yoy_daily, periods.yoy, periods.current, b_start, b_end, idx, granularity)

        mom_rate, mom_is_new = calc_growth(curr_val, mom_val)
        yoy_rate, yoy_is_new = calc_growth(curr_val, yoy_val)

        curr_out = _round_cost(curr_val) if is_cost else float(int(curr_val))
        mom_out = _round_cost(mom_val) if is_cost else float(int(mom_val))
        yoy_out = _round_cost(yoy_val) if is_cost else float(int(yoy_val))

        labels.append(label)
        current_series.append(curr_out)
        mom_series.append(mom_out)
        yoy_series.append(yoy_out)
        points.append(
            AnalyticsTrendPoint(
                label=label,
                date=b_start.isoformat(),
                current=curr_out,
                mom=mom_out,
                yoy=yoy_out,
                mom_rate=mom_rate,
                mom_is_new=mom_is_new,
                yoy_rate=yoy_rate,
                yoy_is_new=yoy_is_new,
            )
        )

    return AnalyticsTrendOut(
        period=periods.to_meta(),
        granularity=granularity,
        metric=metric,
        labels=labels,
        current_series=current_series,
        mom_series=mom_series,
        yoy_series=yoy_series,
        points=points,
    )


async def get_departments(
    session: AsyncSession,
    current_user: User,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    parent_dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    sort_by: AnalyticsSortBy = AnalyticsSortBy.COST,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
) -> DeptRankOut:
    """获取基于 DeptClosure 归集且支持 parent_dept_id 下钻的部门排行。"""
    periods = await resolve_periods(session, start_date=start_date, end_date=end_date, currency=currency)
    scope = await resolve_data_scope(session, current_user)
    dept_map, children_map, descendants_map = await _load_dept_topology(session)

    # 下钻 parent_dept_id 时，范围自动收窄至该部门及其子部门（同时仍叠加 build_data_scope_filter 防越权）
    effective_filter_dept_id = parent_dept_id if parent_dept_id is not None else dept_id
    common_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=effective_filter_dept_id,
        include_children=include_children or (parent_dept_id is not None),
        model_code=model_code,
    )
    cost_expr = _converted_cost_expr(periods.currency, periods.usd_to_cny_rate)

    if parent_dept_id is not None:
        target_bucket_ids = sorted(children_map.get(parent_dept_id, []))
    else:
        target_bucket_ids = _resolve_root_display_depts(
            dept_map,
            is_all=scope.is_all,
            accessible_dept_ids=scope.dept_ids,
            filter_dept_id=dept_id,
        )

    curr_raw = await _query_raw_dept_stats(session, periods.current, common_filters, cost_expr)
    mom_raw = await _query_raw_dept_stats(session, periods.mom, common_filters, cost_expr)
    yoy_raw = await _query_raw_dept_stats(session, periods.yoy, common_filters, cost_expr)

    items = _build_dept_rank_items(
        curr_raw=curr_raw,
        mom_raw=mom_raw,
        yoy_raw=yoy_raw,
        dept_map=dept_map,
        children_map=children_map,
        descendants_map=descendants_map,
        target_bucket_ids=target_bucket_ids,
        include_children=include_children,
        parent_dept_id=parent_dept_id,
        sort_by=sort_by,
    )

    return DeptRankOut(
        period=periods.to_meta(),
        parent_dept_id=parent_dept_id,
        include_children=include_children,
        sort_by=sort_by,
        items=items,
    )


async def _query_user_period_costs(
    session: AsyncSession,
    window: DateWindow,
    common_filters: list[Any],
    cost_expr: Any,
    user_ids: list[int],
) -> dict[int, Decimal]:
    if not user_ids:
        return {}
    stmt = (
        select(AIUsageLog.user_id, func.coalesce(func.sum(cost_expr), 0))
        .where(*common_filters, *_window_clause(window), AIUsageLog.user_id.in_(user_ids))
        .group_by(AIUsageLog.user_id)
    )
    rows = (await session.execute(stmt)).all()
    return {int(uid): Decimal(str(val)) for uid, val in rows}


async def get_users(
    session: AsyncSession,
    current_user: User,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    keyword: Optional[str] = None,
    sort_by: AnalyticsSortBy = AnalyticsSortBy.COST,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, list[UserRankItem]]:
    """分页查询个人 AI 调用与开销排行（全部采用历史快照字段，不受调岗/删会话影响）。"""
    periods = await resolve_periods(session, start_date=start_date, end_date=end_date, currency=currency)
    common_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
    )
    if keyword:
        cleaned_kw = keyword.strip()
        if cleaned_kw:
            common_filters.append(
                or_(
                    AIUsageLog.username.contains(cleaned_kw),
                    AIUsageLog.dept_name.contains(cleaned_kw),
                )
            )

    cost_expr = _converted_cost_expr(periods.currency, periods.usd_to_cny_rate)
    curr_where = [*common_filters, *_window_clause(periods.current)]

    total_users = int(
        (await session.scalar(select(func.count(func.distinct(AIUsageLog.user_id))).where(*curr_where))) or 0
    )
    if total_users == 0:
        return 0, []

    turns_expr = func.count(func.distinct(case((AIUsageLog.trace_id != "", AIUsageLog.trace_id)))).label(
        "distinct_turns"
    )
    empty_trace_expr = func.sum(case((AIUsageLog.trace_id == "", 1), else_=0)).label("empty_trace_calls")
    calls_col = func.count(AIUsageLog.id).label("calls")
    prompt_col = func.coalesce(func.sum(AIUsageLog.prompt_tokens), 0).label("prompt_tokens")
    completion_col = func.coalesce(func.sum(AIUsageLog.completion_tokens), 0).label("completion_tokens")
    tokens_col = func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label("total_tokens")
    cost_col = func.coalesce(func.sum(cost_expr), 0).label("cost")

    order_col = {
        AnalyticsSortBy.COST: cost_col,
        AnalyticsSortBy.CALLS: calls_col,
        AnalyticsSortBy.TOKENS: tokens_col,
    }[sort_by]

    offset = (page - 1) * page_size
    page_stmt = (
        select(
            AIUsageLog.user_id,
            calls_col,
            turns_expr,
            empty_trace_expr,
            prompt_col,
            completion_col,
            tokens_col,
            cost_col,
        )
        .where(*curr_where)
        .group_by(AIUsageLog.user_id)
        .order_by(order_col.desc(), calls_col.desc(), AIUsageLog.user_id.asc())
        .offset(offset)
        .limit(page_size)
    )
    page_rows = (await session.execute(page_stmt)).all()
    if not page_rows:
        return total_users, []

    page_user_ids = [int(r[0]) for r in page_rows]

    # 拉取当前页用户在本期最新一条快照（username / dept_id / dept_name）
    latest_rn = (
        func.row_number()
        .over(partition_by=AIUsageLog.user_id, order_by=(AIUsageLog.created_at.desc(), AIUsageLog.id.desc()))
        .label("rn")
    )
    latest_subq = (
        select(
            AIUsageLog.user_id,
            AIUsageLog.username,
            AIUsageLog.dept_id,
            AIUsageLog.dept_name,
            latest_rn,
        )
        .where(*curr_where, AIUsageLog.user_id.in_(page_user_ids))
        .subquery()
    )
    latest_rows = (
        await session.execute(
            select(
                latest_subq.c.user_id,
                latest_subq.c.username,
                latest_subq.c.dept_id,
                latest_subq.c.dept_name,
            ).where(latest_subq.c.rn == 1)
        )
    ).all()
    snapshot_map: dict[int, tuple[str, Optional[int], str]] = {
        int(r[0]): (str(r[1] or ""), int(r[2]) if r[2] is not None else None, str(r[3] or "")) for r in latest_rows
    }

    # 拉取当前页用户最常用模型快照
    model_rows = (
        await session.execute(
            select(
                AIUsageLog.user_id,
                AIUsageLog.model_code,
                func.coalesce(func.max(AIUsageLog.model_name), ""),
                func.count(AIUsageLog.id).label("cnt"),
                func.coalesce(func.sum(cost_expr), 0).label("m_cost"),
            )
            .where(*curr_where, AIUsageLog.user_id.in_(page_user_ids))
            .group_by(AIUsageLog.user_id, AIUsageLog.model_code)
            .order_by(AIUsageLog.user_id, func.count(AIUsageLog.id).desc(), func.sum(cost_expr).desc())
        )
    ).all()
    top_model_map: dict[int, tuple[str, str]] = {}
    for uid, m_code, m_name, _, _ in model_rows:
        uid_int = int(uid)
        if uid_int not in top_model_map:
            top_model_map[uid_int] = (str(m_code), str(m_name or m_code))

    # 仅查询当前页用户的环比/同比费用（不带关键字过滤以免用户名变更导致基期丢失）
    base_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
    )
    mom_costs = await _query_user_period_costs(session, periods.mom, base_filters, cost_expr, page_user_ids)
    yoy_costs = await _query_user_period_costs(session, periods.yoy, base_filters, cost_expr, page_user_ids)

    items: list[UserRankItem] = []
    for row in page_rows:
        uid = int(row[0])
        calls = int(row[1])
        turns = int(row[2]) + int(row[3])
        p_tok = int(row[4])
        c_tok = int(row[5])
        t_tok = int(row[6])
        cost_d = Decimal(str(row[7]))
        username, snap_dept_id, snap_dept_name = snapshot_map.get(uid, (f"user#{uid}", None, ""))
        top_code, top_name = top_model_map.get(uid, ("", ""))

        mom_d = mom_costs.get(uid, _ZERO)
        yoy_d = yoy_costs.get(uid, _ZERO)
        mom_rate, mom_is_new = calc_growth(cost_d, mom_d)
        yoy_rate, yoy_is_new = calc_growth(cost_d, yoy_d)

        items.append(
            UserRankItem(
                user_id=uid,
                username=username,
                dept_id=snap_dept_id,
                dept_name=snap_dept_name or "未分配部门",
                calls=calls,
                conversation_turns=turns,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=t_tok,
                cost=_round_cost(cost_d),
                mom_prev=_round_cost(mom_d),
                mom_rate=mom_rate,
                mom_is_new=mom_is_new,
                yoy_prev=_round_cost(yoy_d),
                yoy_rate=yoy_rate,
                yoy_is_new=yoy_is_new,
                is_new=mom_is_new,
                top_model_code=top_code,
                top_model_name=top_name,
            )
        )

    return total_users, items


async def get_models(
    session: AsyncSession,
    current_user: User,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
) -> ModelShareOut:
    """汇总各模型/供应商费用、Token 与调用占比，区分外部付费与本地免费模型。"""
    periods = await resolve_periods(session, start_date=start_date, end_date=end_date, currency=currency)
    common_filters = await _build_common_filters(
        session,
        current_user,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
    )
    cost_expr = _converted_cost_expr(periods.currency, periods.usd_to_cny_rate)

    stmt = (
        select(
            AIUsageLog.model_code,
            func.coalesce(func.max(AIUsageLog.model_name), ""),
            func.coalesce(func.max(AIUsageLog.provider_type), ""),
            func.bool_or(AIUsageLog.is_local),
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.prompt_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.completion_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
            func.coalesce(func.sum(cost_expr), 0),
        )
        .where(*common_filters, *_window_clause(periods.current))
        .group_by(AIUsageLog.model_code)
        .order_by(func.sum(cost_expr).desc(), func.count(AIUsageLog.id).desc())
    )
    rows = (await session.execute(stmt)).all()

    total_cost = sum((Decimal(str(r[8])) for r in rows), _ZERO)
    total_calls = sum((int(r[4]) for r in rows), 0)
    total_tokens = sum((int(r[7]) for r in rows), 0)

    paid_cost = _ZERO
    paid_calls = 0
    local_calls = 0
    items: list[ModelShareItem] = []

    for r in rows:
        m_code = str(r[0])
        m_name = str(r[1] or m_code)
        provider_type = str(r[2] or "")
        is_local = bool(r[3])
        calls = int(r[4])
        p_tok = int(r[5])
        c_tok = int(r[6])
        t_tok = int(r[7])
        cost_d = Decimal(str(r[8]))

        if is_local:
            local_calls += calls
        else:
            paid_calls += calls
            paid_cost += cost_d

        items.append(
            ModelShareItem(
                model_code=m_code,
                model_name=m_name,
                provider_type=provider_type,
                is_local=is_local,
                calls=calls,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=t_tok,
                cost=_round_cost(cost_d),
                cost_share_rate=_round_share(cost_d, total_cost),
                calls_share_rate=_round_share(calls, total_calls),
                tokens_share_rate=_round_share(t_tok, total_tokens),
            )
        )

    return ModelShareOut(
        period=periods.to_meta(),
        total_cost=_round_cost(total_cost),
        total_calls=total_calls,
        total_tokens=total_tokens,
        paid_cost=_round_cost(paid_cost),
        paid_calls=paid_calls,
        local_calls=local_calls,
        items=items,
    )


def _format_rate_text(rate: float | None, is_new: bool) -> str:
    if is_new:
        return "新增"
    if rate is None:
        return "-"
    return f"{rate:+.2f}%"


async def generate_analytics_csv(
    session: AsyncSession,
    current_user: User,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dept_id: Optional[int] = None,
    parent_dept_id: Optional[int] = None,
    include_children: bool = True,
    model_code: Optional[str] = None,
    keyword: Optional[str] = None,
    sort_by: AnalyticsSortBy = AnalyticsSortBy.COST,
    currency: AnalyticsCurrency = AnalyticsCurrency.CNY,
) -> tuple[bytes, int, int]:
    """生成 UTF-8-SIG 编码的部门 + 个人统计汇总 CSV 字节流。"""
    dept_out = await get_departments(
        session,
        current_user,
        start_date=start_date,
        end_date=end_date,
        dept_id=dept_id,
        parent_dept_id=parent_dept_id,
        include_children=include_children,
        model_code=model_code,
        sort_by=sort_by,
        currency=currency,
    )

    # 导出个人全量（受数据权限约束，分批拉取防内存峰值）
    all_users: list[UserRankItem] = []
    batch_size = 200
    cur_page = 1
    while True:
        total, batch = await get_users(
            session,
            current_user,
            start_date=start_date,
            end_date=end_date,
            dept_id=dept_id,
            include_children=include_children,
            model_code=model_code,
            keyword=keyword,
            sort_by=sort_by,
            currency=currency,
            page=cur_page,
            page_size=batch_size,
        )
        all_users.extend(batch)
        if len(all_users) >= total or not batch:
            break
        cur_page += 1

    buf = io.StringIO()
    writer = csv.writer(buf)
    meta = dept_out.period

    writer.writerow(["AI 用量与开销统计报表"])
    writer.writerow(["统计周期", f"{meta.start_date} ~ {meta.end_date}"])
    writer.writerow(["环比基期", f"{meta.mom_start_date} ~ {meta.mom_end_date}"])
    writer.writerow(["同比基期", f"{meta.yoy_start_date} ~ {meta.yoy_end_date}"])
    writer.writerow(["展示币种", meta.currency.value, "USD/CNY 参考汇率", meta.usd_to_cny_rate])
    writer.writerow(
        ["筛选部门 ID", dept_id if dept_id is not None else "全部", "包含子部门", "是" if include_children else "否"]
    )
    writer.writerow(["筛选模型", model_code or "全部"])
    writer.writerow([])

    writer.writerow(["一、部门统计汇总"])
    writer.writerow(
        [
            "部门ID",
            "部门名称",
            "调用次数",
            "输入Token",
            "输出Token",
            "总Token",
            f"费用({meta.currency.value})",
            "占比(%)",
            "环比基期",
            "环比增幅",
            "同比基期",
            "同比增幅",
        ]
    )
    for d_item in dept_out.items:
        writer.writerow(
            [
                d_item.dept_id if d_item.dept_id is not None else "",
                d_item.dept_name,
                d_item.calls,
                d_item.prompt_tokens,
                d_item.completion_tokens,
                d_item.total_tokens,
                f"{d_item.cost:.6f}",
                f"{d_item.share_rate:.2f}",
                d_item.mom_prev,
                _format_rate_text(d_item.mom_rate, d_item.mom_is_new),
                d_item.yoy_prev,
                _format_rate_text(d_item.yoy_rate, d_item.yoy_is_new),
            ]
        )

    writer.writerow([])
    writer.writerow(["二、个人调用明细统计"])
    writer.writerow(
        [
            "用户ID",
            "用户名(快照)",
            "部门(快照)",
            "调用次数",
            "对话轮次",
            "输入Token",
            "输出Token",
            "总Token",
            f"费用({meta.currency.value})",
            f"环比基期费用({meta.currency.value})",
            "费用环比增幅",
            f"同比基期费用({meta.currency.value})",
            "费用同比增幅",
            "最常用模型",
        ]
    )
    for u_item in all_users:
        writer.writerow(
            [
                u_item.user_id,
                u_item.username,
                u_item.dept_name,
                u_item.calls,
                u_item.conversation_turns,
                u_item.prompt_tokens,
                u_item.completion_tokens,
                u_item.total_tokens,
                f"{u_item.cost:.6f}",
                f"{u_item.mom_prev:.6f}",
                _format_rate_text(u_item.mom_rate, u_item.mom_is_new),
                f"{u_item.yoy_prev:.6f}",
                _format_rate_text(u_item.yoy_rate, u_item.yoy_is_new),
                u_item.top_model_name or u_item.top_model_code,
            ]
        )

    return buf.getvalue().encode("utf-8-sig"), len(dept_out.items), len(all_users)
