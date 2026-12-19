import time
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.ai_model import ai_model_controller
from app.core.database import get_session
from app.core.operate_log import compute_field_diff, record_operate_log
from app.log import logger
from app.models.agent import AIModelConfig
from app.models.enums import OperateType
from app.schemas.agent import AIModelCreate, AIModelTestIn, AIModelTestOut, AIModelUpdate
from app.schemas.base import Success, SuccessExtra
from app.services.agent.crypto import decrypt_api_key
from app.settings.config import settings

router = APIRouter()

_DIFF_EXCLUDES = frozenset({"api_key_encrypted", "updated_at"})


@router.get("/list", summary="查看 AI 模型配置列表")
async def list_ai_models(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=200, description="每页数量"),
    keyword: Optional[str] = Query(None, description="编码、名称或模型ID关键字"),
    provider_type: Optional[str] = Query(None, description="供应商类型"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if keyword:
        where_clauses.append(
            or_(
                AIModelConfig.code.contains(keyword),
                AIModelConfig.name.contains(keyword),
                AIModelConfig.model_name.contains(keyword),
            )
        )
    if provider_type:
        where_clauses.append(AIModelConfig.provider_type == provider_type)
    if status is not None:
        where_clauses.append(AIModelConfig.status == status)

    total, items = await ai_model_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[AIModelConfig.sort, AIModelConfig.id],
    )
    data = [ai_model_controller.serialize_model(item) for item in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看 AI 模型配置详情")
async def get_ai_model(
    id: int = Query(..., description="模型配置 ID"),
    session: AsyncSession = Depends(get_session),
):
    obj = await ai_model_controller.get(session, id=id)
    return Success(data=ai_model_controller.serialize_model(obj))


@router.post("/create", summary="新增 AI 模型配置")
async def create_ai_model(
    model_in: AIModelCreate,
    session: AsyncSession = Depends(get_session),
):
    if await ai_model_controller.get_by_code(session, model_in.code):
        raise HTTPException(status_code=400, detail=f"模型编码 '{model_in.code}' 已存在")

    try:
        created = await ai_model_controller.create_model(session, model_in)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    await record_operate_log(
        session,
        type="ai_model",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"新增 AI 模型配置 {created.name} ({created.code})",
    )
    await session.commit()
    return Success(msg="创建成功", data=ai_model_controller.serialize_model(created))


@router.post("/update", summary="更新 AI 模型配置")
async def update_ai_model(
    model_in: AIModelUpdate,
    session: AsyncSession = Depends(get_session),
):
    if await ai_model_controller.get_by_code(session, model_in.code, exclude_id=model_in.id):
        raise HTTPException(status_code=400, detail=f"模型编码 '{model_in.code}' 已被其他配置占用")

    before_obj = await ai_model_controller.get(session, id=model_in.id)
    before_snapshot = ai_model_controller.serialize_model(before_obj)

    try:
        updated = await ai_model_controller.update_model(session, model_in)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    after_snapshot = ai_model_controller.serialize_model(updated)
    await record_operate_log(
        session,
        type="ai_model",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新 AI 模型配置 {updated.name} ({updated.code})",
        extra=compute_field_diff(before_snapshot, after_snapshot, exclude_fields=_DIFF_EXCLUDES),
    )
    await session.commit()
    return Success(msg="更新成功", data=after_snapshot)


@router.delete("/delete", summary="删除 AI 模型配置")
async def delete_ai_model(
    id: int = Query(..., description="模型配置 ID"),
    session: AsyncSession = Depends(get_session),
):
    deleted = await ai_model_controller.soft_delete_model(session, id=id)
    await record_operate_log(
        session,
        type="ai_model",
        sub_type=OperateType.DELETE,
        biz_id=deleted.id,
        action=f"删除 AI 模型配置 {deleted.name} ({deleted.code})",
    )
    await session.commit()
    return Success(msg="删除成功")


@router.post("/test", summary="测试 AI 模型连通性")
async def test_ai_model(
    req_in: AIModelTestIn,
    session: AsyncSession = Depends(get_session),
):
    existing: AIModelConfig | None = None
    if req_in.id is not None:
        existing = await ai_model_controller.get(session, id=req_in.id)

    base_url = req_in.base_url or (existing.base_url.rstrip("/") if existing else "")
    model_name = (req_in.model_name or "").strip() or (existing.model_name if existing else "")
    is_local = req_in.is_local if req_in.base_url else (existing.is_local if existing else req_in.is_local)
    use_proxy = req_in.use_proxy if req_in.base_url else (existing.use_proxy if existing else req_in.use_proxy)
    timeout_seconds = req_in.timeout_seconds

    if not base_url or not model_name:
        raise HTTPException(status_code=400, detail="请提供有效的 base_url 与 model_name，或传入已保存的模型 id")

    api_key = (req_in.api_key or "").strip()
    if not api_key and existing and existing.api_key_encrypted:
        try:
            api_key = decrypt_api_key(existing.api_key_encrypted)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not is_local and not api_key:
        raise HTTPException(status_code=400, detail="非本地模型测试连通性时必须提供 api_key")

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    client_kwargs: dict = {"timeout": httpx.Timeout(timeout_seconds)}
    if is_local:
        # 本地/内网端点强制跳过系统环境变量代理，防止被劫持返回 502
        client_kwargs["trust_env"] = False
    elif use_proxy and settings.AI_PROXY_URL.strip():
        client_kwargs["proxy"] = settings.AI_PROXY_URL.strip()

    endpoint = f"{base_url}/chat/completions"
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": "请只回复 OK"}],
        "max_tokens": 16,
        "temperature": 0,
    }

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code >= 400:
            error_text = resp.text[:500]
            result = AIModelTestOut(
                ok=False,
                latency_ms=latency_ms,
                error_detail=f"上游返回 HTTP {resp.status_code}: {error_text}",
            )
            return Success(msg="连通性测试失败", data=result.model_dump())

        body = resp.json()
        choices = body.get("choices") or []
        reply = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            reply = str(msg.get("content") or "").strip()[:200]

        result = AIModelTestOut(ok=True, latency_ms=latency_ms, model_reply=reply)
        return Success(msg="连通性测试成功", data=result.model_dump())
    except httpx.HTTPError as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.warning(f"AI 模型连通性探测失败 endpoint={endpoint}: {exc}")
        result = AIModelTestOut(ok=False, latency_ms=latency_ms, error_detail=str(exc)[:500])
        return Success(msg="连通性测试失败", data=result.model_dump())
