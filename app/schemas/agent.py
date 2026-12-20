from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CommonStatus


class AIModelProviderType(StrEnum):
    """AI 模型供应商协议类型。"""

    GEMINI_OPENAI = "gemini_openai"
    OPENAI_COMPATIBLE = "openai_compatible"
    OLLAMA = "ollama"
    VLLM = "vllm"


class AIModelBase(BaseModel):
    """AI 模型配置公共字段。"""

    code: str = Field(..., min_length=1, max_length=64, description="模型唯一编码")
    name: str = Field(..., min_length=1, max_length=100, description="前端展示名称")
    provider_type: AIModelProviderType = Field(..., description="供应商类型")
    base_url: str = Field(..., min_length=1, max_length=255, description="OpenAI 兼容接口基地址")
    model_name: str = Field(..., min_length=1, max_length=128, description="上游模型 ID")
    is_local: bool = Field(False, description="是否本地/内网部署")
    use_proxy: bool = Field(False, description="外部模型是否走 AI_PROXY_URL 代理")
    admin_only: bool = Field(False, description="是否仅管理员可见")
    supports_tools: bool = Field(True, description="是否支持 Tool Calling")
    temperature: Decimal = Field(Decimal("0.20"), ge=Decimal("0"), le=Decimal("2"), description="采样温度")
    max_tokens: int = Field(4096, ge=1, le=1048576, description="单次最大输出 Token 数")
    input_price_per_million: Decimal = Field(Decimal("0.0000"), ge=Decimal("0"), description="输入单价(每百万 Token)")
    output_price_per_million: Decimal = Field(Decimal("0.0000"), ge=Decimal("0"), description="输出单价(每百万 Token)")
    currency: Literal["USD", "CNY"] = Field("USD", description="计价币种")
    timeout_seconds: int = Field(120, ge=5, le=600, description="超时秒数")
    is_default: bool = Field(False, description="是否为默认模型")
    status: CommonStatus = Field(CommonStatus.NORMAL, description="状态(0正常 1停用)")
    sort: int = Field(0, description="排序权重")
    remark: str = Field("", max_length=500, description="备注")

    @field_validator("code", "name", "base_url", "model_name")
    @classmethod
    def _strip_required_str(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return value.rstrip("/")


class AIModelCreate(AIModelBase):
    """创建 AI 模型配置入参。"""

    api_key: Optional[str] = Field(None, description="API Key（外部模型必填，本地免密模型可空）")

    @model_validator(mode="after")
    def _validate_remote_api_key(self) -> "AIModelCreate":
        if not self.is_local and not (self.api_key and self.api_key.strip()):
            raise ValueError("非本地模型必须填写 api_key")
        return self


class AIModelUpdate(AIModelBase):
    """更新 AI 模型配置入参（api_key 留空或未传时保留原密文）。"""

    id: int = Field(..., description="主键 ID")
    api_key: Optional[str] = Field(None, description="新 API Key（留空保留原值）")


class AIModelTestIn(BaseModel):
    """测试 AI 模型连通性入参（支持传 id 测试已保存模型，或直接传表单参数测试）。"""

    id: Optional[int] = Field(None, description="已保存模型配置 ID")
    base_url: Optional[str] = Field(None, max_length=255, description="测试端点基地址")
    model_name: Optional[str] = Field(None, max_length=128, description="测试上游模型 ID")
    api_key: Optional[str] = Field(None, description="临时 API Key（编辑态留空且传 id 时回退原密钥）")
    is_local: bool = Field(False, description="是否本地/内网部署")
    use_proxy: bool = Field(False, description="是否走 AI_PROXY_URL 代理")
    timeout_seconds: int = Field(30, ge=5, le=120, description="探测超时秒数")

    @field_validator("base_url")
    @classmethod
    def _validate_optional_base_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return None
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return cleaned


class AIModelTestOut(BaseModel):
    """模型连通性测试结果。"""

    ok: bool = Field(..., description="是否连通成功")
    latency_ms: int = Field(..., description="请求耗时毫秒数")
    model_reply: str = Field("", description="模型返回文本摘要")
    error_detail: str = Field("", description="失败详情")


# ==================== Phase 3: AI 助手对话、工具、审批与附件契约 ====================


class AgentExecutionMode(StrEnum):
    """AI 助手执行风控策略模式。"""

    SAFE_READONLY = "safe_readonly"
    CONFIRM_WRITE = "confirm_write"
    AUTO_WRITE = "auto_write"


class AgentApprovalStatus(StrEnum):
    """写/高危操作审批单状态。"""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    FAILED = "failed"
    EXPIRED = "expired"


AgentSSEEventName = Literal[
    "session",
    "delta",
    "tool_start",
    "tool_result",
    "approval_required",
    "domain_mutated",
    "done",
    "error",
]

AGENT_SSE_EVENTS: tuple[AgentSSEEventName, ...] = (
    "session",
    "delta",
    "tool_start",
    "tool_result",
    "approval_required",
    "domain_mutated",
    "done",
    "error",
)


class AgentAvailableModelOut(BaseModel):
    """面向用户态对话界面的轻量可选模型信息（绝不含密钥与内部配置）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="模型配置 ID")
    code: str = Field(..., description="模型唯一编码")
    name: str = Field(..., description="模型展示名称")
    provider_type: str = Field(..., description="供应商类型")
    is_local: bool = Field(..., description="是否本地部署")
    is_default: bool = Field(..., description="是否为默认模型")
    supports_tools: bool = Field(True, description="是否支持 Tool Calling")
    admin_only: bool = Field(False, description="是否仅管理员可见")


class AgentSuggestionItem(BaseModel):
    """冷启动快捷指令胶囊。"""

    label: str = Field(..., max_length=60, description="胶囊短文案")
    prompt: str = Field(..., max_length=500, description="点击后发送的完整指令")
    icon: str = Field("carbon:chat", max_length=64, description="Iconify 图标名")


class AgentPageContext(BaseModel):
    """前端透传的当前页面只读上下文（用于减少用户重复描述）。"""

    route_path: str = Field("", max_length=255, description="当前路由路径")
    page_name: str = Field("", max_length=100, description="当前页面中文名称")
    dept_id: Optional[int] = Field(None, description="当前筛选/选中的部门 ID")
    selected_ids: list[int] = Field(default_factory=list, max_length=200, description="当前表格勾选行 ID 列表")
    extra: dict[str, Any] = Field(default_factory=dict, description="附加只读上下文")


class AgentConversationCreate(BaseModel):
    """新建 AI 对话会话入参。"""

    title: str = Field("新对话", min_length=1, max_length=120, description="会话标题")
    model_config_id: Optional[int] = Field(None, description="初始模型配置 ID")
    execution_mode: AgentExecutionMode = Field(AgentExecutionMode.CONFIRM_WRITE, description="默认执行模式")

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("会话标题不能为空")
        return cleaned


class AgentConversationUpdate(BaseModel):
    """重命名会话或切换执行模式入参。"""

    title: Optional[str] = Field(None, min_length=1, max_length=120, description="新会话标题")
    model_config_id: Optional[int] = Field(None, description="默认模型配置 ID")
    execution_mode: Optional[AgentExecutionMode] = Field(None, description="默认执行模式")

    @field_validator("title")
    @classmethod
    def _clean_optional_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("会话标题不能为空")
        return cleaned


class AgentConversationOut(BaseModel):
    """会话列表/详情返回结构。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    model_config_id: Optional[int] = None
    execution_mode: str
    last_message_at: datetime
    created_at: datetime
    updated_at: datetime


class AgentApprovalDisplayItem(BaseModel):
    """面向业务用户的审批核对项（由后端权威翻译，避免暴露数据库字段名）。"""

    label: str = Field(..., description="中文字段标签，如：登录账号、所属部门、账号状态")
    value: str = Field(..., description="可读业务值，如：前端组、启用、已设置（安全隐藏）")
    emphasis: Literal["normal", "danger", "muted"] = Field("normal", description="视觉强调语义")


class AgentApprovalOut(BaseModel):
    """审批单展示契约（非超管服务端裁剪技术字段，绝不含一次性明文密码）。"""

    approval_uid: str
    conversation_id: int
    message_id: int
    tool_name: str = ""
    risk_level: Literal["write", "destructive"]
    title: str
    action_summary: str = ""
    display_items: list[AgentApprovalDisplayItem] = Field(default_factory=list)
    method: str = ""
    path: str = ""
    params: Optional[dict[str, Any]] = None
    body: Optional[dict[str, Any]] = None
    preview_data: Optional[dict[str, Any]] = None
    status: str
    result_snapshot: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    error_ref_code: str = ""
    trace_id: str = ""
    expires_at: datetime
    confirmed_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None


class AgentApprovalConfirmIn(BaseModel):
    """确认或拒绝审批单入参（统一只读审批卡，禁止接收前端篡改参数）。"""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"] = Field(..., description="审批决策")
    reason: Optional[str] = Field(None, max_length=500, description="拒绝原因（可选）")


class AgentEphemeralSecretCard(BaseModel):
    """阅后即焚一次性安全卡片（仅在本次响应内存中交付，绝不落库）。"""

    type: Literal["password"] = "password"
    title: str
    tool_name: str
    value: str
    warning: str


class AgentApprovalConfirmOut(BaseModel):
    """审批确认/执行返回契约。"""

    approval_uid: str
    status: str
    ok: bool
    summary: str
    result_snapshot: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    error_ref_code: str = ""
    domain_mutated: list[str] = Field(default_factory=list)
    ephemeral_secret: Optional[AgentEphemeralSecretCard] = None
    trace_id: str = ""


class AgentAttachmentOut(BaseModel):
    """上传附件返回元数据与解析预览。"""

    file_id: str
    filename: str
    size: int
    mime_type: str
    ext: Literal[".csv", ".xlsx"]
    row_count: int = 0
    columns: list[str] = Field(default_factory=list)
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)


class AgentMessageOut(BaseModel):
    """会话消息历史条目（关联审批单最新状态，绝不含明文密码）。"""

    id: int
    conversation_id: int
    role: str
    content: str
    attachments: Optional[list[dict[str, Any]]] = None
    tool_calls: Optional[list[dict[str, Any]]] = None
    artifacts: Optional[list[dict[str, Any]]] = None
    approvals: list[AgentApprovalOut] = Field(default_factory=list)
    model_code: str = ""
    trace_id: str = ""
    error_ref_code: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    created_at: datetime


class AgentChatStreamIn(BaseModel):
    """SSE 流式对话请求体。"""

    conversation_id: Optional[int] = Field(None, description="已有会话 ID；为空时自动创建新会话")
    message: str = Field(..., min_length=1, max_length=20000, description="用户输入指令或粘贴的花名册文本")
    model_config_id: Optional[int] = Field(None, description="指定使用的模型配置 ID；为空取默认启用模型")
    execution_mode: AgentExecutionMode = Field(AgentExecutionMode.CONFIRM_WRITE, description="本轮执行模式")
    attachment_file_ids: list[str] = Field(default_factory=list, max_length=10, description="已上传附件 file_id 列表")
    page_context: Optional[AgentPageContext] = Field(None, description="当前所在页面只读上下文")

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("消息内容不能为空")
        return cleaned
