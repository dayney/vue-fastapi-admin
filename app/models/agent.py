from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, SoftDeleteMixin, TimestampMixin
from .enums import CommonStatus


class AIModelConfig(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """AI 模型配置表模型（支持外部 OpenAI-Compatible / Gemini 与本地 Ollama / vLLM 共存）。"""

    __tablename__ = "ai_model_config"
    __table_args__ = (
        Index(
            "uq_ai_model_config_code_active",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_ai_model_config_default_active",
            "is_default",
            unique=True,
            postgresql_where=text("is_default IS TRUE AND deleted_at IS NULL"),
        ),
    )

    code: Mapped[str] = mapped_column(String(64), index=True, comment="模型唯一编码")
    name: Mapped[str] = mapped_column(String(100), comment="前端下拉展示名")
    provider_type: Mapped[str] = mapped_column(String(32), index=True, comment="供应商类型")
    base_url: Mapped[str] = mapped_column(String(255), comment="OpenAI 兼容接口基地址")
    model_name: Mapped[str] = mapped_column(String(128), comment="上游模型 ID")
    api_key_encrypted: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Fernet 加密后的 API Key 密文"
    )
    api_key_masked: Mapped[str] = mapped_column(String(64), default="", server_default=text("''"), comment="脱敏掩码")
    is_local: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否本地/内网部署"
    )
    use_proxy: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="外部模型是否走 AI_PROXY_URL 代理"
    )
    admin_only: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否仅管理员可见"
    )
    supports_tools: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), comment="是否支持 Tool Calling"
    )
    temperature: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("0.20"), server_default=text("0.20"), comment="默认采样温度"
    )
    max_tokens: Mapped[int] = mapped_column(
        Integer, default=4096, server_default=text("4096"), comment="单次响应最大输出 Token 数"
    )
    input_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        default=Decimal("0.0000"),
        server_default=text("0.0000"),
        comment="每百万输入 Token 单价",
    )
    output_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        default=Decimal("0.0000"),
        server_default=text("0.0000"),
        comment="每百万输出 Token 单价",
    )
    currency: Mapped[str] = mapped_column(String(8), default="USD", server_default=text("'USD'"), comment="计价币种")
    timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=120, server_default=text("120"), comment="上游请求超时秒数"
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否为默认模型"
    )
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="排序权重")
    remark: Mapped[str] = mapped_column(String(500), default="", server_default=text("''"), comment="备注")


class AIConversation(Base, IDMixin, TimestampMixin, SoftDeleteMixin):
    """AI 助手对话会话表模型。"""

    __tablename__ = "ai_conversation"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("user.id", ondelete="CASCADE"),
        index=True,
        comment="所属用户 ID",
    )
    title: Mapped[str] = mapped_column(
        String(120), default="新对话", server_default=text("'新对话'"), comment="会话标题"
    )
    model_config_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("ai_model_config.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="最近使用的模型配置 ID",
    )
    execution_mode: Mapped[str] = mapped_column(
        String(32),
        default="confirm_write",
        server_default=text("'confirm_write'"),
        comment="执行模式(confirm_write/safe_readonly/auto_write)",
    )
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
        comment="最后一条消息时间",
    )


class AIMessage(Base, IDMixin):
    """AI 助手对话消息表模型（严禁落库一次性明文密码）。"""

    __tablename__ = "ai_message"

    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_conversation.id", ondelete="CASCADE"),
        index=True,
        comment="所属会话 ID",
    )
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, comment="所属用户 ID")
    role: Mapped[str] = mapped_column(String(16), comment="角色(user/assistant/tool)")
    content: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), comment="消息正文")
    attachments: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONB, nullable=True, comment="附件元数据")
    tool_calls: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONB, nullable=True, comment="工具调用记录")
    artifacts: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONB, nullable=True, comment="结构化制品元数据")
    model_code: Mapped[str] = mapped_column(String(64), default="", server_default=text("''"), comment="模型编码")
    trace_id: Mapped[str] = mapped_column(
        String(64), default="", server_default=text("''"), index=True, comment="追踪ID"
    )
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="输入 Token 数")
    completion_tokens: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), comment="输出 Token 数"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
        comment="创建时间",
    )


class AIActionApproval(Base, IDMixin, TimestampMixin):
    """AI 写/高危操作人工审批单表模型。"""

    __tablename__ = "ai_action_approval"

    approval_uid: Mapped[str] = mapped_column(String(36), unique=True, index=True, comment="对外暴露的 UUID")
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_conversation.id", ondelete="CASCADE"),
        index=True,
        comment="所属会话 ID",
    )
    message_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_message.id", ondelete="CASCADE"),
        index=True,
        comment="关联助手消息 ID",
    )
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, comment="发起用户 ID")
    tool_name: Mapped[str] = mapped_column(String(128), comment="工具名称")
    risk_level: Mapped[str] = mapped_column(String(24), comment="风险等级(write/destructive)")
    title: Mapped[str] = mapped_column(String(200), comment="审批标题")
    http_method: Mapped[str] = mapped_column(String(10), comment="目标 HTTP 方法")
    http_path: Mapped[str] = mapped_column(String(255), comment="目标路由路径")
    request_params: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="Query 参数快照")
    request_body: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="请求体快照")
    file_attachment_ids: Mapped[Optional[list[int]]] = mapped_column(JSONB, nullable=True, comment="关联附件 ID 列表")
    preview_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="预览摘要")
    status: Mapped[str] = mapped_column(
        String(24),
        default="pending",
        server_default=text("'pending'"),
        index=True,
        comment="审批状态(pending/approved/rejected/executed/failed/expired)",
    )
    result_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, comment="执行结果快照（已剥离敏感明文）"
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="失败原因")
    trace_id: Mapped[str] = mapped_column(
        String(64), default="", server_default=text("''"), index=True, comment="追踪ID"
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, comment="过期时间")
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, comment="确认时间")
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, comment="执行时间")


class AIUsageLog(Base, IDMixin):
    """AI 上游调用与开销计量事实流水表模型（不设会话级联外键，确保删会话不丢账单）。"""

    __tablename__ = "ai_usage_log"
    __table_args__ = (
        Index("ix_ai_usage_log_created_dept", "created_at", "dept_id"),
        Index("ix_ai_usage_log_created_user", "created_at", "user_id"),
        Index("ix_ai_usage_log_created_model", "created_at", "model_code"),
    )

    trace_id: Mapped[str] = mapped_column(
        String(64), default="", server_default=text("''"), index=True, comment="追踪ID"
    )
    conversation_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="会话 ID")
    message_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="消息 ID")
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, comment="调用用户 ID")
    username: Mapped[str] = mapped_column(String(64), default="", server_default=text("''"), comment="用户名快照")
    dept_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="部门 ID 快照")
    dept_name: Mapped[str] = mapped_column(String(64), default="", server_default=text("''"), comment="部门名称快照")
    model_config_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="模型配置 ID")
    model_code: Mapped[str] = mapped_column(String(64), index=True, comment="模型编码快照")
    model_name: Mapped[str] = mapped_column(String(100), default="", server_default=text("''"), comment="模型名称快照")
    provider_type: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"), comment="供应商快照")
    is_local: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), comment="是否本地模型")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="输入 Token 数")
    completion_tokens: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), comment="输出 Token 数"
    )
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="总 Token 数")
    input_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        default=Decimal("0.0000"),
        server_default=text("0.0000"),
        comment="输入单价快照(每百万 Token)",
    )
    output_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        default=Decimal("0.0000"),
        server_default=text("0.0000"),
        comment="输出单价快照(每百万 Token)",
    )
    currency: Mapped[str] = mapped_column(String(8), default="USD", server_default=text("'USD'"), comment="币种快照")
    cost_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        default=Decimal("0.000000"),
        server_default=text("0.000000"),
        comment="固化费用金额",
    )
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="上游耗时毫秒数")
    status: Mapped[str] = mapped_column(
        String(16),
        default="success",
        server_default=text("'success'"),
        index=True,
        comment="状态(success/error/aborted)",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
        comment="调用发生时间",
    )
