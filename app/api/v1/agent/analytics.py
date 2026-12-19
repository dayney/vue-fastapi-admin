from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependency import DependAuth
from app.core.operate_log import record_operate_log
from app.models.admin import User
from app.models.enums import OperateType
from app.schemas.ai_analytics import (
    AnalyticsCurrency,
    AnalyticsGranularity,
    AnalyticsMetric,
    AnalyticsSortBy,
)
from app.schemas.base import Success, SuccessExtra
from app.services.agent.analytics import (
    generate_analytics_csv,
    get_departments,
    get_models,
    get_overview,
    get_trend,
    get_users,
)

router = APIRouter()


@router.get("/overview", summary="查看 AI 用量与开销概览")
async def analytics_overview(
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="部门 ID 筛选"),
    include_children: bool = Query(True, description="是否包含子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    result = await get_overview(
        session,
        current_user,
        start_date=start_date,
        end_date=end_date,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
        currency=currency,
    )
    return Success(data=result.model_dump())


@router.get("/trend", summary="查看 AI 用量同比/环比趋势")
async def analytics_trend(
    granularity: AnalyticsGranularity = Query(AnalyticsGranularity.DAY, description="时间粒度(day/week/month)"),
    metric: AnalyticsMetric = Query(AnalyticsMetric.COST, description="统计指标(cost/calls/tokens)"),
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="部门 ID 筛选"),
    include_children: bool = Query(True, description="是否包含子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    result = await get_trend(
        session,
        current_user,
        granularity=granularity,
        metric=metric,
        start_date=start_date,
        end_date=end_date,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
        currency=currency,
    )
    return Success(data=result.model_dump())


@router.get("/departments", summary="查看部门 AI 开销与调用排行")
async def analytics_departments(
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="全局部门筛选 ID"),
    parent_dept_id: Optional[int] = Query(None, description="下钻父部门 ID"),
    include_children: bool = Query(True, description="是否归集子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    sort_by: AnalyticsSortBy = Query(AnalyticsSortBy.COST, description="排序指标(cost/calls/tokens)"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    result = await get_departments(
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
    return Success(data=result.model_dump())


@router.get("/users", summary="查看个人 AI 调用明细排行")
async def analytics_users(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=200, description="每页数量"),
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="部门 ID 筛选"),
    include_children: bool = Query(True, description="是否包含子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    keyword: Optional[str] = Query(None, description="用户名或快照部门关键字"),
    sort_by: AnalyticsSortBy = Query(AnalyticsSortBy.COST, description="排序指标(cost/calls/tokens)"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    total, items = await get_users(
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
        page=page,
        page_size=page_size,
    )
    return SuccessExtra(
        data=[item.model_dump() for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/models", summary="查看模型/供应商费用与调用占比")
async def analytics_models(
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="部门 ID 筛选"),
    include_children: bool = Query(True, description="是否包含子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    result = await get_models(
        session,
        current_user,
        start_date=start_date,
        end_date=end_date,
        dept_id=dept_id,
        include_children=include_children,
        model_code=model_code,
        currency=currency,
    )
    return Success(data=result.model_dump())


@router.get("/export", summary="导出 AI 用量统计汇总 CSV")
async def analytics_export(
    start_date: Optional[date] = Query(None, description="开始日期(YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="结束日期(YYYY-MM-DD)"),
    dept_id: Optional[int] = Query(None, description="部门 ID 筛选"),
    parent_dept_id: Optional[int] = Query(None, description="下钻父部门 ID"),
    include_children: bool = Query(True, description="是否包含子部门"),
    model_code: Optional[str] = Query(None, description="模型编码筛选"),
    keyword: Optional[str] = Query(None, description="个人明细搜索关键字"),
    sort_by: AnalyticsSortBy = Query(AnalyticsSortBy.COST, description="排序指标(cost/calls/tokens)"),
    currency: AnalyticsCurrency = Query(AnalyticsCurrency.CNY, description="展示币种(CNY/USD)"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    csv_bytes, dept_count, user_count = await generate_analytics_csv(
        session,
        current_user,
        start_date=start_date,
        end_date=end_date,
        dept_id=dept_id,
        parent_dept_id=parent_dept_id,
        include_children=include_children,
        model_code=model_code,
        keyword=keyword,
        sort_by=sort_by,
        currency=currency,
    )
    await record_operate_log(
        session,
        type="ai_analytics",
        sub_type=OperateType.EXPORT,
        action=f"导出 AI 用量统计报表 CSV（部门 {dept_count} 条，个人 {user_count} 条）",
        extra={
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "dept_id": dept_id,
            "currency": currency.value,
        },
    )
    await session.commit()
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ai_usage_analytics.csv"'},
    )
