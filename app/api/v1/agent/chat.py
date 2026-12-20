from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ctx import CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.models.admin import User
from app.models.agent import AIActionApproval, AIConversation, AIMessage, AIModelConfig
from app.models.enums import CommonStatus
from app.schemas.agent import (
    AgentApprovalConfirmIn,
    AgentApprovalOut,
    AgentAvailableModelOut,
    AgentChatStreamIn,
    AgentConversationCreate,
    AgentConversationOut,
    AgentConversationUpdate,
    AgentMessageOut,
)
from app.schemas.base import Success
from app.services.agent.orchestrator import (
    agent_orchestrator,
    build_approval_display_maps,
    enforce_ai_rate_limits,
    is_ai_admin,
    resolve_model_config,
    sanitize_tool_calls_for_client,
    serialize_approval_for_client,
)
from app.services.agent.policy import resolve_agent_scope
from app.services.agent.tool_registry import (
    build_suggestions,
    load_user_attachment_meta,
    save_uploaded_attachment,
    verify_and_resolve_export,
)

router = APIRouter()


async def _get_owned_conversation(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> AIConversation:
    """获取归属当前用户的未删除会话（不存在抛 404，跨用户抛 403）。"""
    conv = await session.scalar(
        select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.deleted_at.is_(None),
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="对话会话不存在")
    if int(conv.user_id) != int(user_id):
        raise HTTPException(status_code=403, detail="无权访问其他用户的对话会话")
    return conv


@router.get("/models/available", summary="获取当前用户可用的 AI 模型列表")
async def list_available_models(
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    scope = await resolve_agent_scope(session, current_user)
    allow_admin_models = is_ai_admin(current_user, scope)

    filters = [
        AIModelConfig.deleted_at.is_(None),
        AIModelConfig.status == CommonStatus.NORMAL.value,
    ]
    if not allow_admin_models:
        filters.append(AIModelConfig.admin_only.is_(False))

    rows = list(
        (
            await session.scalars(
                select(AIModelConfig)
                .where(*filters)
                .order_by(AIModelConfig.is_default.desc(), AIModelConfig.sort, AIModelConfig.id)
            )
        ).all()
    )
    data = [AgentAvailableModelOut.model_validate(item).model_dump(mode="json") for item in rows]
    return Success(data=data)


@router.get("/suggestions", summary="获取冷启动快捷指令胶囊")
async def get_suggestions(
    route_path: str = Query("", max_length=255, description="当前前端路由路径"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    scope = await resolve_agent_scope(session, current_user)
    items = build_suggestions(scope, route_path)
    return Success(data=[item.model_dump() for item in items])


@router.get("/conversations", summary="获取当前用户会话列表")
async def list_conversations(
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    rows = list(
        (
            await session.scalars(
                select(AIConversation)
                .where(
                    AIConversation.user_id == current_user.id,
                    AIConversation.deleted_at.is_(None),
                )
                .order_by(AIConversation.last_message_at.desc(), AIConversation.id.desc())
                .limit(100)
            )
        ).all()
    )
    data = [AgentConversationOut.model_validate(row).model_dump(mode="json") for row in rows]
    return Success(data=data)


@router.post("/conversations", summary="新建对话会话")
async def create_conversation(
    body: AgentConversationCreate,
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    scope = await resolve_agent_scope(session, current_user)
    model_config_id: Optional[int] = None
    if body.model_config_id is not None:
        model = await resolve_model_config(session, current_user, scope, body.model_config_id)
        model_config_id = int(model.id)
    else:
        try:
            default_model = await resolve_model_config(session, current_user, scope, None)
            model_config_id = int(default_model.id)
        except HTTPException:
            model_config_id = None

    conv = AIConversation(
        user_id=current_user.id,
        title=body.title,
        model_config_id=model_config_id,
        execution_mode=body.execution_mode.value,
        last_message_at=datetime.now(timezone.utc),
    )
    session.add(conv)
    await session.flush()
    await session.refresh(conv)
    data = AgentConversationOut.model_validate(conv).model_dump(mode="json")
    await session.commit()
    return Success(msg="创建成功", data=data)


@router.patch("/conversations/{conversation_id}", summary="更新对话会话标题或模式")
async def update_conversation(
    conversation_id: int,
    body: AgentConversationUpdate,
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    conv = await _get_owned_conversation(session, conversation_id, current_user.id)
    if body.title is not None:
        conv.title = body.title
    if body.execution_mode is not None:
        conv.execution_mode = body.execution_mode.value
    if body.model_config_id is not None:
        scope = await resolve_agent_scope(session, current_user)
        model = await resolve_model_config(session, current_user, scope, body.model_config_id)
        conv.model_config_id = int(model.id)
    await session.flush()
    await session.refresh(conv)
    data = AgentConversationOut.model_validate(conv).model_dump(mode="json")
    await session.commit()
    return Success(msg="更新成功", data=data)


@router.delete("/conversations/{conversation_id}", summary="软删除对话会话")
async def delete_conversation(
    conversation_id: int,
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    conv = await _get_owned_conversation(session, conversation_id, current_user.id)
    conv.deleted_at = datetime.now(timezone.utc)
    await session.commit()
    return Success(msg="删除成功")


@router.get("/conversations/{conversation_id}/messages", summary="获取会话消息历史")
async def list_conversation_messages(
    conversation_id: int,
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    conv = await _get_owned_conversation(session, conversation_id, current_user.id)
    messages = list(
        (
            await session.scalars(
                select(AIMessage)
                .where(
                    AIMessage.conversation_id == conv.id,
                    AIMessage.user_id == current_user.id,
                )
                .order_by(AIMessage.id.asc())
            )
        ).all()
    )

    include_tech = bool(current_user.is_superuser)
    approvals_by_msg: dict[int, list[AgentApprovalOut]] = {}
    if messages:
        msg_ids = [int(m.id) for m in messages]
        approvals = list(
            (
                await session.scalars(
                    select(AIActionApproval)
                    .where(
                        AIActionApproval.conversation_id == conv.id,
                        AIActionApproval.user_id == current_user.id,
                        AIActionApproval.message_id.in_(msg_ids),
                    )
                    .order_by(AIActionApproval.id.asc())
                )
            ).all()
        )
        name_maps = await build_approval_display_maps(session, approvals)
        for appr in approvals:
            approvals_by_msg.setdefault(int(appr.message_id), []).append(
                serialize_approval_for_client(
                    appr,
                    include_tech_details=include_tech,
                    name_maps=name_maps,
                )
            )

    data = [
        AgentMessageOut(
            id=int(m.id),
            conversation_id=int(m.conversation_id),
            role=m.role,
            content=m.content,
            attachments=m.attachments,
            tool_calls=sanitize_tool_calls_for_client(m.tool_calls, include_tech_details=include_tech),
            artifacts=m.artifacts,
            approvals=approvals_by_msg.get(int(m.id), []),
            model_code=m.model_code if include_tech else "",
            trace_id=m.trace_id if include_tech else "",
            prompt_tokens=int(m.prompt_tokens),
            completion_tokens=int(m.completion_tokens),
            created_at=m.created_at,
        ).model_dump(mode="json")
        for m in messages
    ]
    return Success(data=data)


@router.post("/chat/stream", summary="AI 助手 SSE 流式对话")
async def chat_stream(
    req: AgentChatStreamIn,
    request: Request,
    token: str = Header(..., description="用户访问令牌"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    # 前置校验：双层限流(429)、模型权限(403/404)、会话归属(403/404)、附件归属(403/404)
    await enforce_ai_rate_limits(session, current_user)
    scope = await resolve_agent_scope(session, current_user)
    await resolve_model_config(session, current_user, scope, req.model_config_id)
    if req.conversation_id is not None:
        await _get_owned_conversation(session, req.conversation_id, current_user.id)

    preloaded_attachments: list[dict] = []
    for fid in req.attachment_file_ids:
        preloaded_attachments.append(await load_user_attachment_meta(fid, current_user.id))

    trace_id = CTX_TRACE_ID.get() or request.headers.get("x-request-id", "")
    client_ip = CTX_CLIENT_IP.get()
    user_agent = CTX_USER_AGENT.get()

    event_gen = agent_orchestrator.stream_chat(
        fastapi_app=request.app,
        req=req,
        current_user=current_user,
        user_token=token,
        trace_id=trace_id,
        client_ip=client_ip,
        user_agent=user_agent,
        preloaded_attachments=preloaded_attachments,
    )
    return StreamingResponse(
        event_gen,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/approvals/{approval_uid}/confirm", summary="确认或拒绝 AI 操作审批单")
async def confirm_approval(
    approval_uid: str,
    body: AgentApprovalConfirmIn,
    request: Request,
    token: str = Header(..., description="用户访问令牌"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    trace_id = CTX_TRACE_ID.get() or request.headers.get("x-request-id", "")
    client_ip = CTX_CLIENT_IP.get()
    user_agent = CTX_USER_AGENT.get()

    try:
        result = await agent_orchestrator.confirm_approval(
            session=session,
            fastapi_app=request.app,
            approval_uid=approval_uid,
            req=body,
            current_user=current_user,
            user_token=token,
            trace_id=trace_id,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    except HTTPException:
        # 持久化过期/权限撤销等状态更新后再抛出 HTTP 异常
        await session.commit()
        raise

    await session.commit()
    return Success(msg=result.summary, data=result.model_dump(mode="json"))


@router.post("/attachments/upload", summary="上传待导入附件（仅限 .csv / .xlsx）")
async def upload_attachment(
    file: UploadFile = File(..., description="待导入文件 (.csv / .xlsx)"),
    current_user: User = DependAuth,
):
    content_bytes = await file.read()
    meta = await save_uploaded_attachment(
        user_id=current_user.id,
        filename=file.filename or "upload.csv",
        content_bytes=content_bytes,
        mime_type=file.content_type or "",
    )
    return Success(msg="上传成功", data=meta)


@router.get("/exports/{export_token}", summary="下载 AI 导出的文件")
async def download_export(
    export_token: str,
    current_user: User = DependAuth,
):
    file_path, meta = await verify_and_resolve_export(export_token, current_user.id)
    return FileResponse(
        path=str(file_path),
        media_type=str(meta.get("media_type") or "text/csv; charset=utf-8"),
        filename=str(meta.get("filename") or "export.csv"),
    )
