import asyncio
import json
import uuid
import weakref
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.config import get_config_value
from app.core import database
from app.core.ctx import CTX_TRACE_ID
from app.core.operate_log import record_operate_log
from app.core.rate_limit import rate_limiter
from app.log import logger
from app.models.admin import Dept, Role, User
from app.models.agent import AIActionApproval, AIConversation, AIMessage, AIModelConfig
from app.models.enums import CommonStatus, DataScope, OperateType, UserSex
from app.models.post import Post
from app.schemas.agent import (
    AgentApprovalConfirmIn,
    AgentApprovalConfirmOut,
    AgentApprovalDisplayItem,
    AgentApprovalOut,
    AgentApprovalStatus,
    AgentChatStreamIn,
    AgentEphemeralSecretCard,
    AgentExecutionMode,
    AgentPageContext,
)
from app.services.agent.llm_client import (
    AgentConfigError,
    AgentUpstreamError,
    OpenAICompatibleClient,
    build_usage_context,
)
from app.services.agent.loopback import AgentAuditMeta, AsgiLoopbackExecutor
from app.services.agent.policy import (
    ActionRisk,
    AuthorizedToolScope,
    extract_ephemeral_secret,
    is_endpoint_denied,
    resolve_agent_scope,
    sanitize_tool_output_for_llm,
)
from app.services.agent.tool_registry import (
    TOOL_SPEC_MAP,
    ToolSpec,
    discover_admin_apis,
    get_available_tools,
    infer_domains_from_path,
    load_normalized_import_csv,
    load_user_attachment_meta,
    normalize_and_preview_users_import_data,
    register_export_file,
    resolve_tool_risk,
)
from app.settings.config import settings

MAX_REACT_STEPS = 6
_LLM_RESULT_CHAR_LIMIT = 12000
_SENSITIVE_APPROVAL_KEYS = frozenset(
    {
        "password",
        "old_password",
        "new_password",
        "password_hash",
        "api_key",
        "api_key_encrypted",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "private_key",
    }
)

# 按运行中事件循环绑定并发信号量，避免 pytest 多事件循环复用报 RuntimeError
_loop_semaphores: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = weakref.WeakKeyDictionary()


def _get_concurrency_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _loop_semaphores.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(max(1, int(settings.AI_MAX_CONCURRENCY)))
        _loop_semaphores[loop] = sem
    return sem


def format_sse_event(event: str, data: dict[str, Any]) -> str:
    """编码标准 SSE 文本帧。"""
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def is_ai_admin(current_user: User, scope: AuthorizedToolScope) -> bool:
    """判断用户是否可查看/使用标记为 admin_only 的高阶模型。"""
    if current_user.is_superuser:
        return True
    return scope.can_call("GET", "/api/v1/ai-model/list") or scope.can_call("POST", "/api/v1/ai-model/create")


async def enforce_ai_rate_limits(session: AsyncSession, current_user: User) -> None:
    """校验双层限流：每分钟速率限流 (ai.rate_limit_per_minute) + 每日提问轮次上限 (ai.daily_turn_limit)。"""
    per_minute = int(await get_config_value(session, "ai.rate_limit_per_minute"))
    if per_minute > 0:
        rate_limiter.check("ai_chat_minute", f"user:{current_user.id}", per_minute, 60)

    daily_limit = int(await get_config_value(session, "ai.daily_turn_limit"))
    if daily_limit > 0:
        day_start_utc = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today_turns = int(
            await session.scalar(
                select(func.count())
                .select_from(AIMessage)
                .where(
                    AIMessage.user_id == current_user.id,
                    AIMessage.role == "user",
                    AIMessage.created_at >= day_start_utc,
                )
            )
            or 0
        )
        if today_turns >= daily_limit:
            raise HTTPException(
                status_code=429,
                detail=f"今日 AI 对话次数已达上限（{daily_limit} 轮），请明日再试",
            )


async def resolve_model_config(
    session: AsyncSession,
    current_user: User,
    scope: AuthorizedToolScope,
    model_config_id: int | None,
) -> AIModelConfig:
    """解析并校验本轮对话可用的 AI 模型配置（非管理员严禁调用 admin_only 模型）。"""
    allow_admin_models = is_ai_admin(current_user, scope)

    if model_config_id is not None:
        model = await session.scalar(
            select(AIModelConfig).where(
                AIModelConfig.id == model_config_id,
                AIModelConfig.deleted_at.is_(None),
                AIModelConfig.status == CommonStatus.NORMAL.value,
            )
        )
        if model is None:
            raise HTTPException(status_code=404, detail="指定的 AI 模型配置不存在或已停用")
        if model.admin_only and not allow_admin_models:
            raise HTTPException(status_code=403, detail="当前账号无权使用仅管理员可见的高阶模型")
        return model

    base_filters = [
        AIModelConfig.deleted_at.is_(None),
        AIModelConfig.status == CommonStatus.NORMAL.value,
    ]
    if not allow_admin_models:
        base_filters.append(AIModelConfig.admin_only.is_(False))

    default_model = await session.scalar(
        select(AIModelConfig)
        .where(*base_filters, AIModelConfig.is_default.is_(True))
        .order_by(AIModelConfig.sort, AIModelConfig.id)
        .limit(1)
    )
    if default_model is not None:
        return default_model

    fallback_model = await session.scalar(
        select(AIModelConfig).where(*base_filters).order_by(AIModelConfig.sort, AIModelConfig.id).limit(1)
    )
    if fallback_model is None:
        raise HTTPException(status_code=503, detail="暂无可用的 AI 模型配置，请联系管理员在「AI 模型管理」中添加")
    return fallback_model


def build_system_prompt(
    *,
    current_user: User,
    execution_mode: AgentExecutionMode,
    page_context: AgentPageContext | None,
    attachments: list[dict[str, Any]],
) -> str:
    """构建带业务聚焦护栏、一次性打包追问与智能分段审批约束的 System Prompt。"""
    mode_desc = {
        AgentExecutionMode.SAFE_READONLY: (
            "当前为「只读分析」模式，仅允许查询与分析，严禁发起创建/修改/删除/导入等写操作。"
        ),
        AgentExecutionMode.CONFIRM_WRITE: (
            "当前为「确认写入」模式，查询直接执行；所有写操作与高危操作都将生成只读审批确认卡片等待人工确认。"
        ),
        AgentExecutionMode.AUTO_WRITE: (
            "当前为「自动普通写入」模式，查询与普通新增/修改直接执行；"
            "删除、批量停用、密码重置、角色授权变更等高危操作仍强制弹出审批确认卡片。"
        ),
    }[execution_mode]

    lines = [
        "你是 Vue FastAPI Admin 后台管理系统的官方业务执行与数据分析助手（AI Agent）。",
        f"当前操作人：{current_user.username}（超级管理员：{'是' if current_user.is_superuser else '否'}）。",
        mode_desc,
        "",
        "【核心纪律（必须严格遵守）】",
        (
            "1. 业务聚焦护栏：你只协助处理本后台管理系统的查询、数据统计、资源 CRUD、批量导入导出与运维排查任务。"
            "遇到写诗、讲笑话、泛娱乐闲聊或与后台无关的问题，请礼貌且简短地拒答，并引导用户描述后台业务需求。"
        ),
        (
            "2. 严禁臆测 ID 与字段：涉及部门、岗位、角色等关联对象时，必须先调用 list_depts / list_posts / "
            "list_roles 查询准确 ID；遇到工具列表未覆盖的模块（如字典、参数配置、公告、定时任务、日志、在线会话等），"
            "先调用 discover_admin_apis 再用 call_admin_api。"
        ),
        (
            "3. 缺失必填字段一次性打包追问：执行写操作（如新增用户、创建角色）前若缺少必填字段，"
            "必须在一次回复中一次性打包列出所有缺失必填项（附格式说明或建议默认值），严禁一问一答挤牙膏式追问；"
            "信息集齐后再发起工具调用触发只读审批确认卡片。"
        ),
        (
            "4. 智能分段审批：同类多对象操作（如批量建用户、批量启停、批量删除）优先合并使用批量导入或批量工具"
            "生成单张批量审批卡；跨实体且存在前后 ID 依赖的复合任务（如先建角色拿到 role_id 再绑定用户），"
            "按依赖阶段分步执行，严禁捏造尚未生成的 ID。"
        ),
        (
            "5. 导入与导出闭环：用户上传 .csv/.xlsx 附件或粘贴花名册文本要求导入时，"
            "先调用 normalize_and_preview_users_import 完成表头映射归一化与校验预览，"
            "告知用户通过数/冲突数/错误明细，再调用 confirm_users_import_csv 弹出审批确认卡。"
            "导出数据时必须调用 export_users_csv 并告知用户通过下载卡片获取文件，切勿在正文倾倒整张大表。"
        ),
        (
            "6. 敏感信息红线：切勿索要或复述明文密钥、令牌与密码。重置密码后明文密码将由系统通过「阅后即焚」"
            "安全卡片直接交付操作员，你不会看到也无需猜测新密码。"
        ),
        "7. 全程使用简洁清晰的简体中文回答；当工具返回权限不足或黑名单拦截时，如实说明原因，禁止尝试绕过。",
    ]

    if page_context and (page_context.route_path or page_context.page_name):
        ctx_parts = [f"路由={page_context.route_path or '-'}", f"页面={page_context.page_name or '-'}"]
        if page_context.dept_id is not None:
            ctx_parts.append(f"选中部门ID={page_context.dept_id}")
        if page_context.selected_ids:
            ctx_parts.append(f"勾选行ID={page_context.selected_ids[:20]}")
        lines.append("")
        lines.append("【当前页面上下文】" + "，".join(ctx_parts))

    if attachments:
        att_desc = "；".join(
            f"file_id={a['file_id']}（文件名={a['filename']}，大小={a['size']}字节）" for a in attachments
        )
        lines.append("")
        lines.append(
            "【本轮已上传附件】"
            + att_desc
            + "。若用户要求导入用户，请直接将对应 file_id 传入 normalize_and_preview_users_import。"
        )

    return "\n".join(lines)


def _strip_sensitive_fields_in_place(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if k.lower() in _SENSITIVE_APPROVAL_KEYS:
            cleaned[k] = "***"
        elif isinstance(v, dict):
            cleaned[k] = _strip_sensitive_fields_in_place(v)
        elif isinstance(v, list):
            cleaned[k] = [_strip_sensitive_fields_in_place(i) if isinstance(i, dict) else i for i in v]
        else:
            cleaned[k] = v
    return cleaned


_USER_SEX_LABELS: dict[int, str] = {
    UserSex.UNKNOWN.value: "未知",
    UserSex.MALE.value: "男",
    UserSex.FEMALE.value: "女",
}

_COMMON_STATUS_LABELS: dict[int, str] = {
    CommonStatus.NORMAL.value: "启用",
    CommonStatus.DISABLED.value: "停用",
}

_DATA_SCOPE_LABELS: dict[int, str] = {
    DataScope.ALL.value: "全部数据",
    DataScope.CUSTOM.value: "自定义部门",
    DataScope.DEPT.value: "本部门",
    DataScope.DEPT_AND_CHILD.value: "本部门及以下",
    DataScope.SELF.value: "仅本人",
}

_FIELD_LABELS: dict[str, str] = {
    "username": "登录账号",
    "alias": "真实姓名",
    "nickname": "昵称",
    "email": "电子邮箱",
    "phone": "手机号",
    "sex": "性别",
    "status": "账号状态",
    "password": "登录密码",
    "new_password": "新密码",
    "dept_id": "所属部门",
    "role_ids": "分配角色",
    "post_ids": "所属岗位",
    "user_id": "目标用户",
    "user_ids": "目标用户",
    "role_id": "目标角色",
    "name": "名称",
    "code": "编码",
    "desc": "描述",
    "sort": "排序",
    "data_scope": "数据权限范围",
    "data_scope_dept_ids": "数据权限部门",
    "menu_ids": "菜单与按钮权限",
    "api_infos": "接口权限",
    "remark": "备注",
    "title": "标题",
    "key": "配置键",
    "value": "配置值",
    "content": "内容",
    "type": "类型",
    "enabled": "是否启用",
    "cron": "执行周期",
    "normalized_file_id": "导入批次编号",
}


@dataclass(slots=True)
class ApprovalNameMaps:
    """审批单关联对象 ID → 中文显示名批量缓存（杜绝 N+1 查询）。"""

    depts: dict[int, str] = field(default_factory=dict)
    roles: dict[int, str] = field(default_factory=dict)
    posts: dict[int, str] = field(default_factory=dict)
    users: dict[int, str] = field(default_factory=dict)


def _to_int_list(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []
    result: list[int] = []
    for item in raw:
        if isinstance(item, int) and not isinstance(item, bool):
            result.append(item)
        elif isinstance(item, str) and item.isdigit():
            result.append(int(item))
    return result


def _to_int_value(raw: Any) -> int | None:
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    if isinstance(raw, str) and raw.isdigit():
        return int(raw)
    return None


async def build_approval_display_maps(
    session: AsyncSession,
    approvals: Sequence[AIActionApproval],
) -> ApprovalNameMaps:
    """批量预加载一批审批单引用到的部门/角色/岗位/用户名称（每张表最多 1 次 IN 查询）。"""
    dept_ids: set[int] = set()
    role_ids: set[int] = set()
    post_ids: set[int] = set()
    user_ids: set[int] = set()

    for appr in approvals:
        merged: dict[str, Any] = {}
        if isinstance(appr.request_params, dict):
            merged.update(appr.request_params)
        if isinstance(appr.request_body, dict):
            merged.update(appr.request_body)

        if (did := _to_int_value(merged.get("dept_id"))) is not None:
            dept_ids.add(did)
        dept_ids.update(_to_int_list(merged.get("data_scope_dept_ids")))
        role_ids.update(_to_int_list(merged.get("role_ids")))
        post_ids.update(_to_int_list(merged.get("post_ids")))
        if (uid := _to_int_value(merged.get("user_id"))) is not None:
            user_ids.add(uid)
        user_ids.update(_to_int_list(merged.get("user_ids")))
        if (rid := _to_int_value(merged.get("role_id"))) is not None:
            role_ids.add(rid)

        target_id = _to_int_value(merged.get("id"))
        if target_id is not None:
            if appr.tool_name in {"update_user", "delete_user", "reset_user_password"}:
                user_ids.add(target_id)
            elif appr.tool_name in {"update_role", "delete_role", "update_role_permissions"}:
                role_ids.add(target_id)

    name_maps = ApprovalNameMaps()
    if dept_ids:
        rows = (await session.execute(select(Dept.id, Dept.name).where(Dept.id.in_(dept_ids)))).all()
        name_maps.depts = {int(r[0]): str(r[1]) for r in rows}
    if role_ids:
        rows = (await session.execute(select(Role.id, Role.name).where(Role.id.in_(role_ids)))).all()
        name_maps.roles = {int(r[0]): str(r[1]) for r in rows}
    if post_ids:
        rows = (await session.execute(select(Post.id, Post.name).where(Post.id.in_(post_ids)))).all()
        name_maps.posts = {int(r[0]): str(r[1]) for r in rows}
    if user_ids:
        rows = (await session.execute(select(User.id, User.username, User.alias).where(User.id.in_(user_ids)))).all()
        for uid, username, alias in rows:
            label = f"{alias}（{username}）" if alias and str(alias).strip() else str(username)
            name_maps.users[int(uid)] = label
    return name_maps


def _format_ref_name(item_id: int, mapping: dict[int, str]) -> str:
    resolved = mapping.get(item_id)
    if resolved:
        return resolved
    return f"ID={item_id}（未找到）"


def _format_ref_list(ids: list[int], mapping: dict[int, str]) -> str:
    if not ids:
        return "未分配"
    names = [_format_ref_name(i, mapping) for i in ids[:10]]
    suffix = f" 等共 {len(ids)} 项" if len(ids) > 10 else ""
    return "、".join(names) + suffix


def _format_generic_value(key: str, val: Any) -> str:
    if key.lower() in _SENSITIVE_APPROVAL_KEYS:
        return "已设置（安全隐藏）"
    if isinstance(val, bool):
        return "是" if val else "否"
    if isinstance(val, list):
        return f"共 {len(val)} 项" if val else "空"
    if isinstance(val, dict):
        return f"{len(val)} 项配置"
    return str(val)


def _display_item(
    label: str,
    value: str,
    emphasis: Literal["normal", "danger", "muted"] = "normal",
) -> AgentApprovalDisplayItem:
    return AgentApprovalDisplayItem(label=label, value=value, emphasis=emphasis)


def _append_user_fields(
    items: list[AgentApprovalDisplayItem],
    payload: dict[str, Any],
    name_maps: ApprovalNameMaps,
    *,
    is_create: bool,
) -> None:
    if not is_create and (uid := _to_int_value(payload.get("id"))) is not None:
        items.append(_display_item("目标用户", _format_ref_name(uid, name_maps.users)))
    if (username := payload.get("username")) not in (None, ""):
        items.append(_display_item("登录账号", str(username)))
    if (alias := payload.get("alias")) not in (None, ""):
        items.append(_display_item("真实姓名", str(alias)))
    if (nickname := payload.get("nickname")) not in (None, ""):
        items.append(_display_item("昵称", str(nickname)))
    if (email := payload.get("email")) not in (None, ""):
        items.append(_display_item("电子邮箱", str(email)))
    if (phone := payload.get("phone")) not in (None, ""):
        items.append(_display_item("手机号", str(phone)))
    if "password" in payload and payload.get("password") not in (None, ""):
        items.append(_display_item("登录密码", "已设置（安全隐藏）", "muted"))
    if (did := _to_int_value(payload.get("dept_id"))) is not None:
        items.append(_display_item("所属部门", _format_ref_name(did, name_maps.depts)))
    if "role_ids" in payload:
        rids = _to_int_list(payload.get("role_ids"))
        if rids or not is_create:
            items.append(_display_item("分配角色", _format_ref_list(rids, name_maps.roles)))
    if "post_ids" in payload:
        pids = _to_int_list(payload.get("post_ids"))
        if pids or not is_create:
            items.append(_display_item("所属岗位", _format_ref_list(pids, name_maps.posts)))
    if (sex_val := _to_int_value(payload.get("sex"))) is not None:
        items.append(_display_item("性别", _USER_SEX_LABELS.get(sex_val, f"未知（{sex_val}）")))
    if (status_val := _to_int_value(payload.get("status"))) is not None:
        emphasis: Literal["normal", "danger", "muted"] = "danger" if status_val != 0 else "normal"
        items.append(_display_item("账号状态", _COMMON_STATUS_LABELS.get(status_val, f"状态 {status_val}"), emphasis))
    if (remark := payload.get("remark")) not in (None, ""):
        items.append(_display_item("备注", str(remark)))


def _append_role_fields(
    items: list[AgentApprovalDisplayItem],
    payload: dict[str, Any],
    name_maps: ApprovalNameMaps,
    *,
    is_create: bool,
) -> None:
    if not is_create and (rid := _to_int_value(payload.get("id"))) is not None:
        items.append(_display_item("目标角色", _format_ref_name(rid, name_maps.roles)))
    if (name := payload.get("name")) not in (None, ""):
        items.append(_display_item("角色名称", str(name)))
    if (code := payload.get("code")) not in (None, ""):
        items.append(_display_item("角色编码", str(code)))
    if (desc := payload.get("desc")) not in (None, ""):
        items.append(_display_item("角色描述", str(desc)))
    if (ds_val := _to_int_value(payload.get("data_scope"))) is not None:
        items.append(_display_item("数据范围", _DATA_SCOPE_LABELS.get(ds_val, f"范围 {ds_val}")))
    if "data_scope_dept_ids" in payload:
        ds_depts = _to_int_list(payload.get("data_scope_dept_ids"))
        if ds_depts or not is_create:
            items.append(_display_item("数据权限部门", _format_ref_list(ds_depts, name_maps.depts)))
    if (status_val := _to_int_value(payload.get("status"))) is not None:
        emphasis: Literal["normal", "danger", "muted"] = "danger" if status_val != 0 else "normal"
        items.append(_display_item("角色状态", _COMMON_STATUS_LABELS.get(status_val, f"状态 {status_val}"), emphasis))
    if (sort_val := _to_int_value(payload.get("sort"))) is not None and (sort_val != 0 or not is_create):
        items.append(_display_item("排序值", str(sort_val)))
    if (remark := payload.get("remark")) not in (None, ""):
        items.append(_display_item("备注", str(remark)))


def build_approval_display_items(
    approval: AIActionApproval,
    name_maps: ApprovalNameMaps | None = None,
) -> tuple[str, list[AgentApprovalDisplayItem]]:
    """基于实际待执行的 request_params/request_body 生成权威中文核对项，杜绝与执行结果偏差。"""
    maps = name_maps or ApprovalNameMaps()
    payload: dict[str, Any] = {}
    if isinstance(approval.request_params, dict):
        payload.update(approval.request_params)
    if isinstance(approval.request_body, dict):
        payload.update(approval.request_body)

    tool = approval.tool_name
    items: list[AgentApprovalDisplayItem] = []

    if tool == "create_user":
        _append_user_fields(items, payload, maps, is_create=True)
        status_label = _COMMON_STATUS_LABELS.get(_to_int_value(payload.get("status")) or 0, "启用")
        return f"将新增 1 个{status_label}状态的系统账号", items

    if tool == "update_user":
        _append_user_fields(items, payload, maps, is_create=False)
        return "将更新该账号的以下资料", items

    if tool == "batch_update_user_status":
        uids = _to_int_list(payload.get("user_ids"))
        status_val = _to_int_value(payload.get("status"))
        is_disable = status_val is not None and status_val != 0
        action_label = "批量停用" if is_disable else "批量启用"
        items.append(_display_item("操作动作", action_label, "danger" if is_disable else "normal"))
        items.append(_display_item("涉及人数", f"{len(uids)} 名用户"))
        items.append(_display_item("目标用户", _format_ref_list(uids, maps.users)))
        items.append(
            _display_item(
                "变更后状态",
                _COMMON_STATUS_LABELS.get(status_val or 0, f"状态 {status_val}"),
                "danger" if is_disable else "normal",
            )
        )
        return f"将{action_label}选中的 {len(uids)} 名用户", items

    if tool == "delete_user":
        uid = _to_int_value(payload.get("user_id"))
        label = _format_ref_name(uid, maps.users) if uid is not None else "未知用户"
        items.append(_display_item("待删除用户", label, "danger"))
        items.append(_display_item("操作影响", "删除后该账号将无法登录系统", "danger"))
        return "将删除指定系统账号，请仔细核对", items

    if tool == "batch_delete_users":
        uids = _to_int_list(payload.get("user_ids"))
        items.append(_display_item("涉及人数", f"{len(uids)} 名用户", "danger"))
        items.append(_display_item("待删除用户", _format_ref_list(uids, maps.users), "danger"))
        items.append(_display_item("操作影响", "批量删除后相关账号将无法登录系统", "danger"))
        return f"将批量删除 {len(uids)} 名系统账号，请谨慎确认", items

    if tool == "reset_user_password":
        uid = _to_int_value(payload.get("user_id"))
        label = _format_ref_name(uid, maps.users) if uid is not None else "未知用户"
        has_custom = bool(payload.get("new_password"))
        items.append(_display_item("目标用户", label, "danger"))
        items.append(
            _display_item(
                "新密码方式",
                "由管理员指定（已安全隐藏）" if has_custom else "系统自动生成 12 位随机强密码",
                "muted",
            )
        )
        items.append(_display_item("交付方式", "执行后通过阅后即焚安全卡片展示一次"))
        return "将重置目标用户登录密码，原密码立即失效", items

    if tool == "create_role":
        _append_role_fields(items, payload, maps, is_create=True)
        return "将新增 1 个系统角色", items

    if tool == "update_role":
        _append_role_fields(items, payload, maps, is_create=False)
        return "将更新该角色的以下配置", items

    if tool == "delete_role":
        rid = _to_int_value(payload.get("role_id"))
        label = _format_ref_name(rid, maps.roles) if rid is not None else "未知角色"
        items.append(_display_item("待删除角色", label, "danger"))
        items.append(_display_item("操作影响", "删除后关联用户将失去该角色授权", "danger"))
        return "将删除指定角色，请谨慎确认", items

    if tool == "update_role_permissions":
        rid = _to_int_value(payload.get("id"))
        label = _format_ref_name(rid, maps.roles) if rid is not None else "未知角色"
        menu_ids = _to_int_list(payload.get("menu_ids"))
        api_infos = payload.get("api_infos") if isinstance(payload.get("api_infos"), list) else []
        items.append(_display_item("目标角色", label, "danger"))
        items.append(_display_item("菜单/按钮权限", f"共 {len(menu_ids)} 项"))
        items.append(_display_item("接口权限", f"共 {len(api_infos)} 项"))
        return "将全量更新该角色的菜单与接口权限", items

    if tool == "confirm_users_import_csv":
        preview = approval.preview_data if isinstance(approval.preview_data, dict) else {}
        filename = str(preview.get("filename") or preview.get("source_filename") or "花名册导入文件")
        total = int(preview.get("total") or 0)
        valid_count = int(preview.get("valid_count") or 0)
        invalid_count = int(preview.get("invalid_count") or 0)
        items.append(_display_item("来源文件", filename))
        items.append(_display_item("总行数", f"{total} 条"))
        items.append(_display_item("可导入数", f"{valid_count} 条"))
        if invalid_count > 0:
            items.append(_display_item("问题行数", f"{invalid_count} 条（导入时将跳过或报错）", "danger"))
        return f"将批量导入校验通过的 {valid_count} 条用户数据", items

    # L2 call_admin_api 或其他动态工具：使用中文标签兜底渲染参数，过滤敏感值与空值
    for key, val in payload.items():
        if val in (None, "", []):
            continue
        label = _FIELD_LABELS.get(key, key)
        if key.lower() in _SENSITIVE_APPROVAL_KEYS:
            items.append(_display_item(label, "已设置（安全隐藏）", "muted"))
        else:
            items.append(_display_item(label, _format_generic_value(key, val)))
    return "请核对以下业务变更信息后确认执行", items


def sanitize_tool_calls_for_client(
    tool_calls: list[dict[str, Any]] | None,
    *,
    include_tech_details: bool,
) -> list[dict[str, Any]] | None:
    """按权限裁剪工具步骤条：非超管剥离内部英文工具名，仅保留中文摘要与执行状态。"""
    if not tool_calls:
        return None
    if include_tech_details:
        return tool_calls
    cleaned: list[dict[str, Any]] = []
    for step in tool_calls:
        if not isinstance(step, dict):
            continue
        raw_summary = str(step.get("summary") or "").strip()
        if not raw_summary or (raw_summary.startswith("执行 ") and raw_summary[3:].isascii()):
            safe_summary = "正在查询后台业务数据"
        else:
            safe_summary = raw_summary
        item: dict[str, Any] = {
            "call_id": str(step.get("call_id") or ""),
            "name": "",
            "summary": safe_summary,
        }
        if "ok" in step:
            item["ok"] = bool(step["ok"])
        if "risk_level" in step and step["risk_level"]:
            item["risk_level"] = step["risk_level"]
        if "result_summary" in step and step["result_summary"]:
            item["result_summary"] = str(step["result_summary"])
        cleaned.append(item)
    return cleaned


def _format_ref_code(trace_id: str | None) -> str:
    cleaned = (trace_id or "").strip()
    return cleaned[:8] if cleaned else ""


def serialize_approval_for_client(
    approval: AIActionApproval,
    *,
    include_tech_details: bool = False,
    name_maps: ApprovalNameMaps | None = None,
) -> AgentApprovalOut:
    """序列化审批单供前端展示（强制脱敏敏感字段；非超管服务端彻底置空技术详情字段）。"""
    action_summary, display_items = build_approval_display_items(approval, name_maps)
    has_failure = bool(
        approval.error_message
        or approval.status in {AgentApprovalStatus.FAILED.value, AgentApprovalStatus.EXPIRED.value}
    )
    error_ref_code = _format_ref_code(approval.trace_id) if has_failure else ""

    safe_preview: dict[str, Any] | None = None
    if approval.preview_data and (include_tech_details or approval.tool_name == "confirm_users_import_csv"):
        safe_preview = sanitize_tool_output_for_llm(approval.preview_data)

    safe_error_message = approval.error_message
    if not include_tech_details and safe_error_message and "/api/v1/" in safe_error_message:
        # ⚠️ [Bug Fix] 防止历史/403 失败原因向非超级管理员泄露后端接口路径
        # 原因：confirm_approval 在 403 分支将 `METHOD /api/v1/...` 写入了 approval.error_message 供日志溯源，
        # 序列化给普通用户时若原样透传会导致前端出现内部接口地址
        # 修复：数据库与 operate_log 保留完整路径，非超管响应统一脱敏为中文业务提示
        safe_error_message = "当前账号权限已变更，无法执行该操作"

    return AgentApprovalOut(
        approval_uid=approval.approval_uid,
        conversation_id=int(approval.conversation_id),
        message_id=int(approval.message_id),
        tool_name=approval.tool_name if include_tech_details else "",
        risk_level="destructive" if approval.risk_level == ActionRisk.DESTRUCTIVE.value else "write",
        title=approval.title,
        action_summary=action_summary,
        display_items=display_items,
        method=approval.http_method if include_tech_details else "",
        path=approval.http_path if include_tech_details else "",
        params=sanitize_tool_output_for_llm(approval.request_params) if include_tech_details else None,
        body=sanitize_tool_output_for_llm(approval.request_body) if include_tech_details else None,
        preview_data=safe_preview,
        status=approval.status,
        result_snapshot=sanitize_tool_output_for_llm(approval.result_snapshot) if include_tech_details else None,
        error_message=safe_error_message,
        error_ref_code=error_ref_code,
        trace_id=approval.trace_id if include_tech_details else "",
        expires_at=approval.expires_at,
        confirmed_at=approval.confirmed_at,
        executed_at=approval.executed_at,
    )


async def _record_approval_lifecycle_log(
    session: AsyncSession,
    approval: AIActionApproval,
    *,
    action: str,
    success: bool,
    decision: str,
    reason: str = "",
    result_summary: str = "",
    user_id: int | None = None,
    username: str | None = None,
) -> None:
    """将审批拒绝/过期/权限拦截/执行失败完整写入 operate_log，供超管通过 trace_id 溯源。"""
    extra: dict[str, Any] = {
        "approval_uid": approval.approval_uid,
        "tool_name": approval.tool_name,
        "decision": decision,
        "request_params": sanitize_tool_output_for_llm(approval.request_params),
        "request_body": _strip_sensitive_fields_in_place(approval.request_body),
    }
    if reason:
        extra["reason"] = reason[:500]
    if result_summary:
        extra["result_summary"] = result_summary[:500]

    effective_action = action if action.startswith("[AI助手]") else f"[AI助手] {action}"
    effective_trace_id = (approval.trace_id or CTX_TRACE_ID.get() or "").strip()
    token = CTX_TRACE_ID.set(effective_trace_id)
    try:
        await record_operate_log(
            session,
            type="ai_approval",
            sub_type=OperateType.OTHER,
            biz_id=approval.approval_uid,
            action=effective_action,
            success=success,
            extra=extra,
            user_id=user_id,
            username=username,
            request_method=approval.http_method,
            request_url=approval.http_path,
        )
    finally:
        CTX_TRACE_ID.reset(token)


def _build_approval_title(tool_name: str, method: str, path: str, args: dict[str, Any]) -> str:
    titles: dict[str, str] = {
        "create_user": f"创建用户 {args.get('username', '')}".strip(),
        "update_user": f"更新用户 ID={args.get('id', '')}".strip(),
        "batch_update_user_status": (
            f"批量{'停用' if int(args.get('status', 0)) != 0 else '启用'} {len(args.get('user_ids', []))} 名用户"
        ),
        "delete_user": f"删除用户 ID={args.get('user_id', '')}".strip(),
        "batch_delete_users": f"批量删除 {len(args.get('user_ids', []))} 名用户",
        "reset_user_password": f"重置用户 ID={args.get('user_id', '')} 密码".strip(),
        "create_role": f"创建角色 {args.get('name', '')}".strip(),
        "update_role": f"更新角色 ID={args.get('id', '')}".strip(),
        "delete_role": f"删除角色 ID={args.get('role_id', '')}".strip(),
        "update_role_permissions": f"变更角色 ID={args.get('id', '')} 权限".strip(),
        "confirm_users_import_csv": "确认批量导入用户花名册",
    }
    return titles.get(tool_name, f"调用 {method} {path}")[:200]


def _split_loopback_request(
    spec: ToolSpec,
    validated_args: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """将校验后的工具参数拆分为 (query_params, json_body)。"""
    if spec.name == "call_admin_api":
        return validated_args.get("query_params"), validated_args.get("json_body")
    if spec.http_method == "GET" or spec.http_method == "DELETE":
        return {k: v for k, v in validated_args.items() if v is not None}, None
    return None, {k: v for k, v in validated_args.items() if v is not None}


def _truncate_for_llm(payload: Any) -> str:
    sanitized = sanitize_tool_output_for_llm(payload)
    text = json.dumps(sanitized, ensure_ascii=False, default=str)
    if len(text) > _LLM_RESULT_CHAR_LIMIT:
        return text[:_LLM_RESULT_CHAR_LIMIT] + "...(内容已截断)"
    return text


def _extract_table_artifact(tool_name: str, json_body: Any) -> dict[str, Any] | None:
    """将列表查询类返回精简为前端可渲染的微表格制品（最多 10 行）。"""
    if tool_name not in {"search_users", "list_roles"} or not isinstance(json_body, dict):
        return None
    rows = json_body.get("data")
    if not isinstance(rows, list) or not rows:
        return None
    preview_rows: list[dict[str, Any]] = []
    if tool_name == "search_users":
        for row in rows[:10]:
            if isinstance(row, dict):
                preview_rows.append(
                    {
                        "id": row.get("id"),
                        "username": row.get("username"),
                        "alias": row.get("alias") or "",
                        "email": row.get("email") or "",
                        "dept": (row.get("dept") or {}).get("name", "") if isinstance(row.get("dept"), dict) else "",
                        "status": "正常" if row.get("status") == 0 else "停用",
                    }
                )
        return {
            "type": "data_table",
            "title": f"用户查询结果（共 {json_body.get('total', len(rows))} 条）",
            "columns": ["id", "username", "alias", "email", "dept", "status"],
            "rows": preview_rows,
            "total": json_body.get("total", len(rows)),
        }
    for row in rows[:10]:
        if isinstance(row, dict):
            preview_rows.append(
                {
                    "id": row.get("id"),
                    "name": row.get("name"),
                    "code": row.get("code") or "",
                    "data_scope": row.get("data_scope"),
                    "status": "正常" if row.get("status") == 0 else "停用",
                }
            )
    return {
        "type": "data_table",
        "title": f"角色查询结果（共 {json_body.get('total', len(rows))} 条）",
        "columns": ["id", "name", "code", "data_scope", "status"],
        "rows": preview_rows,
        "total": json_body.get("total", len(rows)),
    }


def _summarize_response(ok: bool, status_code: int, body: Any) -> str:
    if isinstance(body, dict):
        msg = str(body.get("msg") or body.get("detail") or "")
        if msg:
            return msg[:200]
    return f"HTTP {status_code} {'执行成功' if ok else '执行失败'}"


class AgentOrchestrator:
    """ReAct 多轮规划-执行-审批挂起-恢复编排引擎。"""

    def __init__(self, *, llm_client: OpenAICompatibleClient | None = None) -> None:
        self._llm_client = llm_client or OpenAICompatibleClient()

    async def _load_history_messages(
        self,
        session: AsyncSession,
        conversation_id: int,
        user_id: int,
        *,
        limit: int = 16,
    ) -> list[dict[str, Any]]:
        rows = list(
            (
                await session.scalars(
                    select(AIMessage)
                    .where(
                        AIMessage.conversation_id == conversation_id,
                        AIMessage.user_id == user_id,
                        AIMessage.role.in_(["user", "assistant"]),
                    )
                    .order_by(AIMessage.id.desc())
                    .limit(limit)
                )
            ).all()
        )
        rows.reverse()
        history: list[dict[str, Any]] = []
        for row in rows:
            if row.content:
                history.append({"role": row.role, "content": row.content})
        return history

    async def stream_chat(
        self,
        *,
        fastapi_app: FastAPI,
        req: AgentChatStreamIn,
        current_user: User,
        user_token: str,
        trace_id: str,
        client_ip: str = "",
        user_agent: str = "",
        preloaded_attachments: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]:
        """执行单轮 SSE 流式对话（内部使用独立 AsyncSession，保障流生命周期稳定）。"""
        loopback = AsgiLoopbackExecutor(fastapi_app)
        include_tech = bool(current_user.is_superuser)
        async with database.AsyncSessionLocal() as session:
            try:
                scope = await resolve_agent_scope(session, current_user)
                model_config = await resolve_model_config(session, current_user, scope, req.model_config_id)

                attachments: list[dict[str, Any]] = list(preloaded_attachments or [])
                if not attachments and req.attachment_file_ids:
                    for fid in req.attachment_file_ids:
                        attachments.append(await load_user_attachment_meta(fid, current_user.id))

                # 创建或复用归属当前用户的会话
                if req.conversation_id is not None:
                    conv = await session.scalar(
                        select(AIConversation).where(
                            AIConversation.id == req.conversation_id,
                            AIConversation.deleted_at.is_(None),
                        )
                    )
                    if conv is None:
                        raise HTTPException(status_code=404, detail="对话会话不存在")
                    if int(conv.user_id) != int(current_user.id):
                        raise HTTPException(status_code=403, detail="无权访问其他用户的对话会话")
                    conv.model_config_id = model_config.id
                    conv.execution_mode = req.execution_mode.value
                    if conv.title == "新对话":
                        conv.title = req.message[:40]
                else:
                    conv = AIConversation(
                        user_id=current_user.id,
                        title=req.message[:40] or "新对话",
                        model_config_id=model_config.id,
                        execution_mode=req.execution_mode.value,
                    )
                    session.add(conv)
                    await session.flush()

                # 先读取历史消息，再追加本轮用户消息与占位助手消息
                history = await self._load_history_messages(session, conv.id, current_user.id)
                user_msg = AIMessage(
                    conversation_id=conv.id,
                    user_id=current_user.id,
                    role="user",
                    content=req.message,
                    attachments=attachments or None,
                    model_code=model_config.code,
                    trace_id=trace_id,
                )
                assistant_msg = AIMessage(
                    conversation_id=conv.id,
                    user_id=current_user.id,
                    role="assistant",
                    content="",
                    model_code=model_config.code,
                    trace_id=trace_id,
                )
                session.add_all([user_msg, assistant_msg])
                conv.last_message_at = datetime.now(timezone.utc)
                await session.commit()
                await session.refresh(conv)
                await session.refresh(assistant_msg)

                yield format_sse_event("session", {"conversation_id": int(conv.id), "title": conv.title})

                usage_ctx = await build_usage_context(
                    session,
                    current_user,
                    trace_id=trace_id,
                    conversation_id=int(conv.id),
                    message_id=int(assistant_msg.id),
                )

                system_prompt = build_system_prompt(
                    current_user=current_user,
                    execution_mode=req.execution_mode,
                    page_context=req.page_context,
                    attachments=attachments,
                )
                llm_messages: list[dict[str, Any]] = [
                    {"role": "system", "content": system_prompt},
                    *history,
                    {"role": "user", "content": req.message},
                ]

                available_specs = get_available_tools(scope, req.execution_mode)
                openai_tools = (
                    [spec.to_openai_tool() for spec in available_specs] if model_config.supports_tools else None
                )

                accumulated_text_parts: list[str] = []
                tool_records: list[dict[str, Any]] = []
                artifacts: list[dict[str, Any]] = []
                total_prompt_tokens = 0
                total_completion_tokens = 0
                paused_for_approval = False
                prompt_excerpt = req.message[:200]
                sem = _get_concurrency_semaphore()

                for _step in range(MAX_REACT_STEPS):
                    step_text_parts: list[str] = []
                    step_tool_calls: list[dict[str, Any]] = []
                    step_prompt_tokens = 0
                    step_completion_tokens = 0

                    async with sem:
                        async for chunk in self._llm_client.stream_chat(
                            model_config=model_config,
                            messages=llm_messages,
                            tools=openai_tools,
                            usage_ctx=usage_ctx,
                        ):
                            if chunk.kind == "text_delta":
                                step_text_parts.append(chunk.text)
                                accumulated_text_parts.append(chunk.text)
                                yield format_sse_event("delta", {"content": chunk.text})
                            elif chunk.kind == "tool_call_complete":
                                tc_item: dict[str, Any] = {
                                    "id": chunk.tool_call_id,
                                    "name": chunk.tool_name,
                                    "arguments": chunk.tool_arguments or {},
                                }
                                if chunk.tool_extra_content:
                                    tc_item["extra_content"] = chunk.tool_extra_content
                                step_tool_calls.append(tc_item)
                            elif chunk.kind == "usage":
                                step_prompt_tokens = chunk.prompt_tokens
                                step_completion_tokens = chunk.completion_tokens

                    total_prompt_tokens += step_prompt_tokens
                    total_completion_tokens += step_completion_tokens

                    if not step_tool_calls:
                        break

                    # 记录本轮助手 tool_calls 消息到上下文，供工具返回后继续推理
                    serialized_tool_calls: list[dict[str, Any]] = []
                    for tc in step_tool_calls:
                        serialized_tc: dict[str, Any] = {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                            },
                        }
                        if tc.get("extra_content"):
                            serialized_tc["extra_content"] = tc["extra_content"]
                        serialized_tool_calls.append(serialized_tc)
                    llm_messages.append(
                        {
                            "role": "assistant",
                            "content": "".join(step_text_parts) or None,
                            "tool_calls": serialized_tool_calls,
                        }
                    )

                    for tc in step_tool_calls:
                        call_id = tc["id"]
                        tool_name = tc["name"]
                        raw_args = tc["arguments"]
                        spec = TOOL_SPEC_MAP.get(tool_name)

                        def _fail_tool_step(err_msg: str) -> str:
                            tool_records.append(
                                {"call_id": call_id, "name": tool_name, "ok": False, "summary": err_msg}
                            )
                            llm_messages.append({"role": "tool", "tool_call_id": call_id, "content": err_msg})
                            return format_sse_event(
                                "tool_result",
                                {
                                    "call_id": call_id,
                                    "name": tool_name if include_tech else "",
                                    "ok": False,
                                    "summary": err_msg,
                                },
                            )

                        if spec is None:
                            yield _fail_tool_step(f"未知工具 '{tool_name}'")
                            continue

                        try:
                            validated = spec.args_model.model_validate(raw_args).model_dump(exclude_unset=False)
                        except ValidationError as exc:
                            yield _fail_tool_step(f"工具参数校验失败: {exc.errors()[0]['msg']}")
                            continue

                        try:
                            risk_level, method, path = resolve_tool_risk(spec, validated)
                        except ValueError as exc:
                            yield _fail_tool_step(str(exc))
                            continue

                        # 安全边界与 RBAC 双重硬校验
                        if not spec.always_available or spec.name == "call_admin_api":
                            if is_endpoint_denied(method, path):
                                yield _fail_tool_step("该接口属于系统安全黑名单，禁止 AI 助手调用")
                                continue
                            if not scope.can_call(method, path):
                                yield _fail_tool_step(f"当前账号缺少权限：{method} {path}")
                                continue

                        # 只读模式彻底拦截一切非 READ 操作
                        if req.execution_mode == AgentExecutionMode.SAFE_READONLY and risk_level != ActionRisk.READ:
                            yield _fail_tool_step("当前为只读分析模式，已拦截写/删除操作")
                            continue

                        yield format_sse_event(
                            "tool_start",
                            {
                                "call_id": call_id,
                                "name": tool_name if include_tech else "",
                                "risk_level": risk_level.value,
                                "summary": _build_approval_title(tool_name, method, path, validated)
                                if risk_level != ActionRisk.READ
                                else (f"执行 {tool_name}" if include_tech else "正在查询后台业务数据"),
                            },
                        )

                        # 1) 本地复合工具（只读）
                        if spec.name == "discover_admin_apis":
                            discovered = discover_admin_apis(
                                fastapi_app,
                                scope,
                                keyword=validated["keyword"],
                                domain=validated["domain"],
                            )
                            summary = f"已发现 {len(discovered)} 个当前账号有权调用的后台接口"
                            yield format_sse_event(
                                "tool_result",
                                {
                                    "call_id": call_id,
                                    "name": tool_name if include_tech else "",
                                    "ok": True,
                                    "summary": summary,
                                },
                            )
                            tool_records.append({"call_id": call_id, "name": tool_name, "ok": True, "summary": summary})
                            llm_messages.append(
                                {"role": "tool", "tool_call_id": call_id, "content": _truncate_for_llm(discovered)}
                            )
                            continue

                        if spec.name == "normalize_and_preview_users_import":
                            try:
                                preview = await normalize_and_preview_users_import_data(
                                    session,
                                    user_id=current_user.id,
                                    file_id=validated.get("file_id"),
                                    raw_text=validated.get("raw_text"),
                                )
                                summary = (
                                    f"共解析 {preview['total']} 条：{preview['valid_count']} 条可导入，"
                                    f"{preview['invalid_count']} 条存在问题"
                                )
                                artifact = {"type": "import_preview", "data": preview}
                                artifacts.append(artifact)
                                yield format_sse_event(
                                    "tool_result",
                                    {
                                        "call_id": call_id,
                                        "name": tool_name if include_tech else "",
                                        "ok": True,
                                        "summary": summary,
                                        "artifact": artifact,
                                    },
                                )
                                tool_records.append(
                                    {"call_id": call_id, "name": tool_name, "ok": True, "summary": summary}
                                )
                                llm_messages.append(
                                    {"role": "tool", "tool_call_id": call_id, "content": _truncate_for_llm(preview)}
                                )
                            except (ValueError, HTTPException) as exc:
                                err_msg = exc.detail if isinstance(exc, HTTPException) else str(exc)
                                yield _fail_tool_step(err_msg)
                            continue

                        if spec.name == "export_users_csv":
                            query_params = {k: v for k, v in validated.items() if v not in (None, "")}
                            meta = AgentAuditMeta(
                                conversation_id=int(conv.id),
                                message_id=int(assistant_msg.id),
                                model_code=model_config.code,
                                tool_name=tool_name,
                                user_prompt_excerpt=prompt_excerpt,
                            )
                            lb_res = await loopback.call(
                                method="GET",
                                path="/api/v1/user/export",
                                user_token=user_token,
                                trace_id=trace_id,
                                agent_meta=meta,
                                client_ip=client_ip,
                                user_agent=user_agent,
                                query_params=query_params,
                            )
                            if not lb_res.ok:
                                summary = _summarize_response(False, lb_res.status_code, lb_res.json_body)
                                yield _fail_tool_step(summary)
                                continue
                            dl_info = await register_export_file(
                                user_id=current_user.id,
                                filename="users_export.csv",
                                content_bytes=lb_res.raw_bytes,
                                media_type="text/csv; charset=utf-8",
                            )
                            artifact = {"type": "export_download", "data": dl_info}
                            artifacts.append(artifact)
                            summary = f"已生成用户导出文件（{dl_info['size']} 字节），请点击下载卡片获取"
                            yield format_sse_event(
                                "tool_result",
                                {
                                    "call_id": call_id,
                                    "name": tool_name if include_tech else "",
                                    "ok": True,
                                    "summary": summary,
                                    "artifact": artifact,
                                },
                            )
                            tool_records.append({"call_id": call_id, "name": tool_name, "ok": True, "summary": summary})
                            llm_messages.append(
                                {"role": "tool", "tool_call_id": call_id, "content": _truncate_for_llm(dl_info)}
                            )
                            continue

                        # 2) 写 / 高危操作决策：挂起审批 vs auto_write 直通执行
                        if risk_level != ActionRisk.READ:
                            need_approval = (risk_level == ActionRisk.DESTRUCTIVE) or (
                                req.execution_mode != AgentExecutionMode.AUTO_WRITE
                            )
                            query_params, json_body = _split_loopback_request(spec, validated)
                            preview_data: dict[str, Any] | None = None

                            if spec.name == "confirm_users_import_csv":
                                try:
                                    import_meta, _ = await load_normalized_import_csv(
                                        validated["normalized_file_id"], current_user.id
                                    )
                                    preview_data = {
                                        "normalized_file_id": import_meta["file_id"],
                                        "filename": import_meta["filename"],
                                        "total": import_meta.get("row_count", 0),
                                        "valid_count": import_meta.get("valid_count", 0),
                                        "invalid_count": import_meta.get("invalid_count", 0),
                                        "errors": import_meta.get("errors", [])[:15],
                                    }
                                    json_body = {"normalized_file_id": import_meta["file_id"]}
                                except HTTPException as exc:
                                    yield _fail_tool_step(str(exc.detail))
                                    continue

                            if need_approval:
                                approval = AIActionApproval(
                                    approval_uid=str(uuid.uuid4()),
                                    conversation_id=int(conv.id),
                                    message_id=int(assistant_msg.id),
                                    user_id=int(current_user.id),
                                    tool_name=tool_name,
                                    risk_level=risk_level.value,
                                    title=_build_approval_title(tool_name, method, path, validated),
                                    http_method=method,
                                    http_path=path,
                                    request_params=query_params,
                                    request_body=json_body,
                                    preview_data=preview_data,
                                    status=AgentApprovalStatus.PENDING.value,
                                    trace_id=trace_id,
                                    expires_at=datetime.now(timezone.utc)
                                    + timedelta(minutes=max(1, int(settings.AI_APPROVAL_EXPIRE_MINUTES))),
                                )
                                session.add(approval)
                                await session.flush()

                                name_maps = await build_approval_display_maps(session, [approval])
                                approval_out = serialize_approval_for_client(
                                    approval,
                                    include_tech_details=include_tech,
                                    name_maps=name_maps,
                                )
                                yield format_sse_event("approval_required", approval_out.model_dump(mode="json"))
                                tool_records.append(
                                    {
                                        "call_id": call_id,
                                        "name": tool_name,
                                        "ok": True,
                                        "summary": f"已生成审批单：{approval.title}（等待人工确认）",
                                    }
                                )
                                if not accumulated_text_parts:
                                    hint = f"已生成「{approval.title}」的只读审批确认卡片，请核对参数后点击确认执行。"
                                    accumulated_text_parts.append(hint)
                                    yield format_sse_event("delta", {"content": hint})
                                paused_for_approval = True
                                continue

                            # auto_write 模式下普通 WRITE 操作直通环回执行
                            meta = AgentAuditMeta(
                                conversation_id=int(conv.id),
                                message_id=int(assistant_msg.id),
                                model_code=model_config.code,
                                tool_name=tool_name,
                                user_prompt_excerpt=prompt_excerpt,
                            )
                            multipart_files = None
                            if spec.name == "confirm_users_import_csv":
                                import_meta, csv_bytes = await load_normalized_import_csv(
                                    validated["normalized_file_id"], current_user.id
                                )
                                multipart_files = {
                                    "file": (import_meta["filename"], csv_bytes, "text/csv"),
                                }
                                json_body = None

                            lb_res = await loopback.call(
                                method=method,  # type: ignore[arg-type]
                                path=path,
                                user_token=user_token,
                                trace_id=trace_id,
                                agent_meta=meta,
                                client_ip=client_ip,
                                user_agent=user_agent,
                                query_params=query_params,
                                json_body=json_body,
                                multipart_files=multipart_files,
                            )
                            safe_body, _ = extract_ephemeral_secret(tool_name, lb_res.json_body)
                            summary = _summarize_response(lb_res.ok, lb_res.status_code, safe_body)
                            yield format_sse_event(
                                "tool_result",
                                {
                                    "call_id": call_id,
                                    "name": tool_name if include_tech else "",
                                    "ok": lb_res.ok,
                                    "summary": summary,
                                },
                            )
                            tool_records.append(
                                {"call_id": call_id, "name": tool_name, "ok": lb_res.ok, "summary": summary}
                            )
                            if lb_res.ok:
                                domains = list(spec.domains) or infer_domains_from_path(path)
                                if domains:
                                    yield format_sse_event("domain_mutated", {"domains": domains})
                            llm_messages.append(
                                {"role": "tool", "tool_call_id": call_id, "content": _truncate_for_llm(safe_body)}
                            )
                            continue

                        # 3) 标准只读工具环回执行
                        query_params, json_body = _split_loopback_request(spec, validated)
                        meta = AgentAuditMeta(
                            conversation_id=int(conv.id),
                            message_id=int(assistant_msg.id),
                            model_code=model_config.code,
                            tool_name=tool_name,
                            user_prompt_excerpt=prompt_excerpt,
                        )
                        lb_res = await loopback.call(
                            method=method,  # type: ignore[arg-type]
                            path=path,
                            user_token=user_token,
                            trace_id=trace_id,
                            agent_meta=meta,
                            client_ip=client_ip,
                            user_agent=user_agent,
                            query_params=query_params,
                            json_body=json_body,
                        )
                        safe_body, _ = extract_ephemeral_secret(tool_name, lb_res.json_body)
                        summary = _summarize_response(lb_res.ok, lb_res.status_code, safe_body)
                        artifact = _extract_table_artifact(tool_name, safe_body) if lb_res.ok else None
                        if artifact is not None:
                            artifacts.append(artifact)
                        result_event: dict[str, Any] = {
                            "call_id": call_id,
                            "name": tool_name if include_tech else "",
                            "ok": lb_res.ok,
                            "summary": summary,
                        }
                        if artifact is not None:
                            result_event["artifact"] = artifact
                        yield format_sse_event("tool_result", result_event)
                        tool_records.append(
                            {"call_id": call_id, "name": tool_name, "ok": lb_res.ok, "summary": summary}
                        )
                        llm_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call_id,
                                "content": _truncate_for_llm(
                                    safe_body
                                    if safe_body is not None
                                    else {"status_code": lb_res.status_code, "ok": lb_res.ok}
                                ),
                            }
                        )

                    if paused_for_approval:
                        break

                assistant_msg.content = "".join(accumulated_text_parts)
                assistant_msg.tool_calls = tool_records or None
                assistant_msg.artifacts = artifacts or None
                assistant_msg.prompt_tokens = total_prompt_tokens
                assistant_msg.completion_tokens = total_completion_tokens
                conv.last_message_at = datetime.now(timezone.utc)
                await session.commit()

                yield format_sse_event(
                    "done",
                    {
                        "message_id": int(assistant_msg.id),
                        "trace_id": trace_id if include_tech else "",
                        "usage": {
                            "prompt_tokens": total_prompt_tokens,
                            "completion_tokens": total_completion_tokens,
                        },
                    },
                )
            except HTTPException as exc:
                await session.rollback()
                yield format_sse_event(
                    "error",
                    {"code": exc.status_code, "detail": str(exc.detail), "ref_code": _format_ref_code(trace_id)},
                )
            except AgentConfigError as exc:
                await session.rollback()
                yield format_sse_event(
                    "error",
                    {"code": 503, "detail": str(exc), "ref_code": _format_ref_code(trace_id)},
                )
            except AgentUpstreamError as exc:
                await session.rollback()
                logger.warning(f"上游 LLM 异常 [trace_id={trace_id} status={exc.status_code}]: {exc.detail[:500]}")
                detail_msg = str(exc)
                if exc.detail and exc.detail != detail_msg:
                    detail_msg = f"{detail_msg}：{exc.detail[:240]}"
                yield format_sse_event(
                    "error",
                    {"code": exc.status_code, "detail": detail_msg, "ref_code": _format_ref_code(trace_id)},
                )
            except Exception as exc:
                await session.rollback()
                logger.exception(f"AI 对话编排异常 [trace_id={trace_id}]: {exc}")
                yield format_sse_event(
                    "error",
                    {
                        "code": 500,
                        "detail": "AI 助手处理异常，请稍后重试",
                        "ref_code": _format_ref_code(trace_id),
                    },
                )

    async def confirm_approval(
        self,
        *,
        session: AsyncSession,
        fastapi_app: FastAPI,
        approval_uid: str,
        req: AgentApprovalConfirmIn,
        current_user: User,
        user_token: str,
        trace_id: str,
        client_ip: str = "",
        user_agent: str = "",
    ) -> AgentApprovalConfirmOut:
        """确认或拒绝只读审批单；执行成功后剥离一次性敏感明文密钥，绝不落库。"""
        approval = await session.scalar(select(AIActionApproval).where(AIActionApproval.approval_uid == approval_uid))
        if approval is None:
            raise HTTPException(status_code=404, detail="审批单不存在")
        if int(approval.user_id) != int(current_user.id):
            raise HTTPException(status_code=403, detail="无权操作其他用户发起的审批单")
        if approval.status != AgentApprovalStatus.PENDING.value:
            raise HTTPException(status_code=400, detail=f"审批单当前状态为 '{approval.status}'，不可重复处理")

        include_tech = bool(current_user.is_superuser)
        now = datetime.now(timezone.utc)
        expires_at = approval.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now > expires_at:
            approval.status = AgentApprovalStatus.EXPIRED.value
            approval.error_message = "审批单已过期，请重新发起指令"
            await _record_approval_lifecycle_log(
                session,
                approval,
                action=f"AI审批单已过期：{approval.title}",
                success=False,
                decision="expired",
                reason=approval.error_message,
                user_id=int(current_user.id),
                username=current_user.username,
            )
            approval.request_body = _strip_sensitive_fields_in_place(approval.request_body)
            await session.flush()
            raise HTTPException(status_code=410, detail="审批单已过期，请重新发起指令")

        if req.decision == "reject":
            approval.status = AgentApprovalStatus.REJECTED.value
            approval.confirmed_at = now
            approval.error_message = (req.reason or "").strip() or "用户已拒绝执行"
            await _record_approval_lifecycle_log(
                session,
                approval,
                action=f"已拒绝AI审批操作：{approval.title}",
                success=True,
                decision="reject",
                reason=approval.error_message,
                user_id=int(current_user.id),
                username=current_user.username,
            )
            approval.request_body = _strip_sensitive_fields_in_place(approval.request_body)
            await session.flush()
            effective_trace = approval.trace_id or trace_id
            return AgentApprovalConfirmOut(
                approval_uid=approval.approval_uid,
                status=approval.status,
                ok=True,
                summary="已取消该操作",
                error_message=approval.error_message,
                error_ref_code="",
                trace_id=effective_trace if include_tech else "",
            )

        # 二次 RBAC 与黑名单校验（防止挂起期间权限被回收）
        scope = await resolve_agent_scope(session, current_user)
        if is_endpoint_denied(approval.http_method, approval.http_path) or not scope.can_call(
            approval.http_method, approval.http_path
        ):
            approval.status = AgentApprovalStatus.FAILED.value
            approval.confirmed_at = now
            approval.error_message = f"权限已变更或接口受限：{approval.http_method} {approval.http_path}"
            await _record_approval_lifecycle_log(
                session,
                approval,
                action=f"AI审批执行被拦截（权限变更）：{approval.title}",
                success=False,
                decision="forbidden",
                reason=approval.error_message,
                user_id=int(current_user.id),
                username=current_user.username,
            )
            approval.request_body = _strip_sensitive_fields_in_place(approval.request_body)
            await session.flush()
            raise HTTPException(
                status_code=403,
                detail="当前账号权限已变更，无法执行该操作" if not include_tech else approval.error_message,
            )

        effective_trace_id = approval.trace_id or trace_id
        user_prompt_excerpt = await session.scalar(
            select(AIMessage.content)
            .where(
                AIMessage.conversation_id == approval.conversation_id,
                AIMessage.role == "user",
                AIMessage.id < approval.message_id,
            )
            .order_by(AIMessage.id.desc())
            .limit(1)
        )
        meta = AgentAuditMeta(
            conversation_id=int(approval.conversation_id),
            message_id=int(approval.message_id),
            approval_uid=approval.approval_uid,
            model_code="approval-confirmed",
            tool_name=approval.tool_name,
            user_prompt_excerpt=str(user_prompt_excerpt or "")[:200],
        )

        # 若关联助手消息记录了 model_code，优先复用原模型编码
        origin_model_code = await session.scalar(
            select(AIMessage.model_code).where(AIMessage.id == approval.message_id).limit(1)
        )
        if origin_model_code:
            meta = meta.model_copy(update={"model_code": str(origin_model_code)[:64]})

        multipart_files = None
        json_body = approval.request_body
        if approval.tool_name == "confirm_users_import_csv":
            fid = str((approval.request_body or {}).get("normalized_file_id") or "")
            import_meta, csv_bytes = await load_normalized_import_csv(fid, current_user.id)
            multipart_files = {"file": (import_meta["filename"], csv_bytes, "text/csv")}
            json_body = None

        loopback = AsgiLoopbackExecutor(fastapi_app)
        lb_res = await loopback.call(
            method=approval.http_method,  # type: ignore[arg-type]
            path=approval.http_path,
            user_token=user_token,
            trace_id=effective_trace_id,
            agent_meta=meta,
            client_ip=client_ip,
            user_agent=user_agent,
            query_params=approval.request_params,
            json_body=json_body,
            multipart_files=multipart_files,
        )

        # 核心安全红线：入库前彻底剥离一次性明文密码，并擦除 request_body 中敏感字段
        safe_snapshot, secret_card_dict = extract_ephemeral_secret(approval.tool_name, lb_res.json_body)
        approval.confirmed_at = now
        approval.executed_at = datetime.now(timezone.utc)
        approval.request_body = _strip_sensitive_fields_in_place(approval.request_body)
        approval.result_snapshot = (
            safe_snapshot
            if isinstance(safe_snapshot, dict)
            else {"status_code": lb_res.status_code, "data": safe_snapshot}
        )

        domains: list[str] = []
        if lb_res.ok:
            # 业务信封内若存在 code >= 400（如 Fail(code=400, msg="用户名已存在")），准确标记为 failed
            biz_code = safe_snapshot.get("code") if isinstance(safe_snapshot, dict) else 200
            if isinstance(biz_code, int) and biz_code >= 400:
                approval.status = AgentApprovalStatus.FAILED.value
                approval.error_message = _summarize_response(False, biz_code, safe_snapshot)
                ok = False
            else:
                approval.status = AgentApprovalStatus.EXECUTED.value
                approval.error_message = None
                ok = True
                spec = TOOL_SPEC_MAP.get(approval.tool_name)
                domains = list(spec.domains) if (spec and spec.domains) else infer_domains_from_path(approval.http_path)
        else:
            approval.status = AgentApprovalStatus.FAILED.value
            approval.error_message = _summarize_response(False, lb_res.status_code, safe_snapshot)
            ok = False

        if not ok:
            await _record_approval_lifecycle_log(
                session,
                approval,
                action=f"AI审批执行失败：{approval.title}",
                success=False,
                decision="approve_failed",
                reason=approval.error_message or "",
                result_summary=_summarize_response(False, lb_res.status_code, safe_snapshot),
                user_id=int(current_user.id),
                username=current_user.username,
            )

        await session.flush()

        ephemeral_card = AgentEphemeralSecretCard.model_validate(secret_card_dict) if secret_card_dict else None
        return AgentApprovalConfirmOut(
            approval_uid=approval.approval_uid,
            status=approval.status,
            ok=ok,
            summary=_summarize_response(ok, lb_res.status_code, safe_snapshot),
            result_snapshot=sanitize_tool_output_for_llm(approval.result_snapshot) if include_tech else None,
            error_message=approval.error_message,
            error_ref_code=_format_ref_code(effective_trace_id) if not ok else "",
            domain_mutated=domains,
            ephemeral_secret=ephemeral_card,
            trace_id=effective_trace_id if include_tech else "",
        )


agent_orchestrator = AgentOrchestrator()
