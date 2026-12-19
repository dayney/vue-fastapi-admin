import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.log import logger
from app.models.admin import Dept, User
from app.models.agent import AIModelConfig, AIUsageLog
from app.services.agent.crypto import decrypt_api_key
from app.settings.config import settings

_ONE_MILLION = Decimal("1000000")
_COST_QUANT = Decimal("0.000001")


class AgentConfigError(RuntimeError):
    """AI 模型配置缺失或非法异常（Fail-Fast）。"""


class AgentUpstreamError(RuntimeError):
    """上游 LLM 推理服务请求或协议解析异常。"""

    def __init__(self, message: str, *, status_code: int = 502, detail: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail or message


@dataclass(frozen=True, slots=True)
class LLMUsageContext:
    """调用瞬间快照的用户与部门上下文，用于写入 ai_usage_log 事实表。"""

    trace_id: str
    user_id: int
    username: str
    dept_id: int | None
    dept_name: str
    conversation_id: int | None = None
    message_id: int | None = None


@dataclass(frozen=True, slots=True)
class LLMStreamChunk:
    """统一的流式推理输出分片。"""

    kind: Literal["text_delta", "tool_call_complete", "usage", "finish"]
    text: str = ""
    tool_call_id: str = ""
    tool_name: str = ""
    tool_arguments: dict[str, Any] | None = None
    tool_extra_content: dict[str, Any] | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str = ""


async def build_usage_context(
    session: AsyncSession,
    current_user: User,
    *,
    trace_id: str,
    conversation_id: int | None = None,
    message_id: int | None = None,
) -> LLMUsageContext:
    """显式查询当前用户部门名称快照（禁止懒加载），构造 LLMUsageContext。"""
    dept_id = int(current_user.dept_id) if current_user.dept_id is not None else None
    dept_name = ""
    if dept_id is not None:
        resolved_name = await session.scalar(select(Dept.name).where(Dept.id == dept_id).limit(1))
        dept_name = str(resolved_name or "")
    return LLMUsageContext(
        trace_id=trace_id,
        user_id=int(current_user.id),
        username=current_user.username,
        dept_id=dept_id,
        dept_name=dept_name,
        conversation_id=conversation_id,
        message_id=message_id,
    )


def calculate_usage_cost(
    prompt_tokens: int,
    completion_tokens: int,
    input_price_per_million: Decimal,
    output_price_per_million: Decimal,
) -> Decimal:
    """使用精确 Decimal 计算单次调用费用，严禁浮点运算误差。"""
    prompt_cost = Decimal(max(0, prompt_tokens)) * Decimal(input_price_per_million)
    completion_cost = Decimal(max(0, completion_tokens)) * Decimal(output_price_per_million)
    total = (prompt_cost + completion_cost) / _ONE_MILLION
    return total.quantize(_COST_QUANT, rounding=ROUND_HALF_UP)


async def record_ai_usage_log(
    *,
    model_config: AIModelConfig,
    usage_ctx: LLMUsageContext,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    status: Literal["success", "error", "aborted"],
) -> int:
    """使用独立数据库会话写入不可篡改的 ai_usage_log 计量事实流水。"""
    safe_prompt = max(0, int(prompt_tokens))
    safe_completion = max(0, int(completion_tokens))
    input_price = Decimal(model_config.input_price_per_million)
    output_price = Decimal(model_config.output_price_per_million)
    cost_amount = calculate_usage_cost(safe_prompt, safe_completion, input_price, output_price)

    log_obj = AIUsageLog(
        trace_id=usage_ctx.trace_id[:64],
        conversation_id=usage_ctx.conversation_id,
        message_id=usage_ctx.message_id,
        user_id=usage_ctx.user_id,
        username=usage_ctx.username[:64],
        dept_id=usage_ctx.dept_id,
        dept_name=usage_ctx.dept_name[:64],
        model_config_id=int(model_config.id) if model_config.id is not None else None,
        model_code=model_config.code[:64],
        model_name=model_config.name[:100],
        provider_type=model_config.provider_type[:32],
        is_local=bool(model_config.is_local),
        prompt_tokens=safe_prompt,
        completion_tokens=safe_completion,
        total_tokens=safe_prompt + safe_completion,
        input_price_per_million=input_price,
        output_price_per_million=output_price,
        currency=model_config.currency[:8],
        cost_amount=cost_amount,
        latency_ms=max(0, int(latency_ms)),
        status=status,
    )
    async with database.AsyncSessionLocal() as session:
        session.add(log_obj)
        await session.commit()
        await session.refresh(log_obj)
        return int(log_obj.id)


class _ToolCallAccumulator:
    """按 tool_call index 合并流式分片（兼容增量分片与单块完整返回）。"""

    def __init__(self) -> None:
        self._items: dict[int, dict[str, Any]] = {}

    def feed(self, raw_tool_calls: list[dict[str, Any]]) -> None:
        for fallback_idx, tc in enumerate(raw_tool_calls):
            if not isinstance(tc, dict):
                continue
            idx = int(tc.get("index", fallback_idx))
            entry = self._items.setdefault(
                idx,
                {"id": "", "name": "", "arguments": "", "extra_content": None},
            )
            tc_id = tc.get("id")
            if isinstance(tc_id, str) and tc_id:
                entry["id"] = tc_id
            # Gemini OpenAI 兼容端点在 tool_calls[*].extra_content 下发 google.thought_signature，
            # 必须在后续回传 tool 结果的 assistant 消息中原样保留，否则上游返回 HTTP 400。
            extra_content = tc.get("extra_content")
            if isinstance(extra_content, dict) and extra_content:
                entry["extra_content"] = extra_content
            fn = tc.get("function")
            if isinstance(fn, dict):
                fn_name = fn.get("name")
                if isinstance(fn_name, str) and fn_name:
                    entry["name"] = fn_name
                fn_args = fn.get("arguments")
                if isinstance(fn_args, str):
                    entry["arguments"] += fn_args
                elif isinstance(fn_args, dict):
                    entry["arguments"] = json.dumps(fn_args, ensure_ascii=False)

    def flush(self) -> list[LLMStreamChunk]:
        chunks: list[LLMStreamChunk] = []
        for idx in sorted(self._items):
            entry = self._items[idx]
            raw_args = entry["arguments"].strip() or "{}"
            try:
                parsed_args = json.loads(raw_args)
            except json.JSONDecodeError as exc:
                raise AgentUpstreamError(
                    f"上游模型返回的 tool_call 参数 JSON 非法: {entry['name']}",
                    status_code=502,
                    detail=f"tool={entry['name']}, raw={raw_args[:300]}",
                ) from exc
            if not isinstance(parsed_args, dict):
                raise AgentUpstreamError(
                    f"上游模型返回的 tool_call 参数必须为 JSON 对象: {entry['name']}",
                    status_code=502,
                    detail=f"tool={entry['name']}, raw={raw_args[:300]}",
                )
            chunks.append(
                LLMStreamChunk(
                    kind="tool_call_complete",
                    tool_call_id=entry["id"] or f"call_{idx}",
                    tool_name=entry["name"],
                    tool_arguments=parsed_args,
                    tool_extra_content=entry["extra_content"],
                )
            )
        self._items.clear()
        return chunks


class OpenAICompatibleClient:
    """统一流式推理客户端：兼容 Google AI Studio (Gemini)、OpenAI、DeepSeek 及本地 Ollama / vLLM。"""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    def _build_client_kwargs(self, model_config: AIModelConfig) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "timeout": httpx.Timeout(float(model_config.timeout_seconds)),
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        if model_config.is_local:
            # 本地/内网端点强制跳过系统环境变量代理，防止被劫持返回 502
            kwargs["trust_env"] = False
        elif self._transport is None and model_config.use_proxy and settings.AI_PROXY_URL.strip():
            # ⚠️ [Bug Fix] 注入自定义 transport（如 MockTransport）时不再叠加 proxy
            # 原因：开发机 .env 配置 AI_PROXY_URL 后，httpx.AsyncClient(transport=..., proxy=...)
            # 会忽略 MockTransport 并真实连接本地代理端口
            # 修复：仅在未注入自定义 transport（真实网络请求）时挂载 AI_PROXY_URL
            kwargs["proxy"] = settings.AI_PROXY_URL.strip()
        return kwargs

    def _resolve_api_key(self, model_config: AIModelConfig) -> str:
        if model_config.api_key_encrypted:
            try:
                return decrypt_api_key(model_config.api_key_encrypted)
            except RuntimeError as exc:
                raise AgentConfigError(str(exc)) from exc
        if not model_config.is_local:
            raise AgentConfigError(f"非本地模型 '{model_config.code}' 未配置 API Key")
        return ""

    async def stream_chat(
        self,
        *,
        model_config: AIModelConfig,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        usage_ctx: LLMUsageContext,
    ) -> AsyncIterator[LLMStreamChunk]:
        """流式请求上游 Chat Completions 接口，并确保无论成功/报错/中断均写入 ai_usage_log。"""
        api_key = self._resolve_api_key(model_config)
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model_config.model_name,
            "messages": messages,
            "temperature": float(model_config.temperature),
            "max_tokens": int(model_config.max_tokens),
            "stream": True,
        }
        if model_config.provider_type != "ollama":
            payload["stream_options"] = {"include_usage": True}
        if tools:
            payload["tools"] = tools

        endpoint = f"{model_config.base_url.rstrip('/')}/chat/completions"
        client_kwargs = self._build_client_kwargs(model_config)

        started = time.perf_counter()
        prompt_tokens = 0
        completion_tokens = 0
        # 默认置为 aborted：仅当流完整读完且无异常时切为 success，
        # 确保无论是 CancelledError、GeneratorExit（消费端提前 break/aclose）还是异常都能精确计量。
        status: Literal["success", "error", "aborted"] = "aborted"
        tool_acc = _ToolCallAccumulator()
        finish_reason = ""

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                async with client.stream("POST", endpoint, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        raw_err = (await resp.aread()).decode("utf-8", errors="replace")[:500]
                        status = "error"
                        logger.warning(f"上游模型返回错误 status={resp.status_code} endpoint={endpoint}: {raw_err}")
                        raise AgentUpstreamError(
                            f"上游模型返回 HTTP {resp.status_code}",
                            status_code=resp.status_code,
                            detail=raw_err,
                        )

                    async for line in resp.aiter_lines():
                        stripped = line.strip()
                        if not stripped or not stripped.startswith("data:"):
                            continue
                        data_str = stripped[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            event = json.loads(data_str)
                        except json.JSONDecodeError as exc:
                            status = "error"
                            raise AgentUpstreamError(
                                "上游模型流式 SSE JSON 解析失败",
                                status_code=502,
                                detail=data_str[:300],
                            ) from exc

                        usage = event.get("usage")
                        if isinstance(usage, dict):
                            prompt_tokens = int(usage.get("prompt_tokens") or prompt_tokens)
                            completion_tokens = int(usage.get("completion_tokens") or completion_tokens)
                            yield LLMStreamChunk(
                                kind="usage",
                                prompt_tokens=prompt_tokens,
                                completion_tokens=completion_tokens,
                            )

                        choices = event.get("choices") or []
                        if not choices or not isinstance(choices[0], dict):
                            continue
                        choice = choices[0]
                        delta = choice.get("delta") or {}
                        if isinstance(delta, dict):
                            content = delta.get("content")
                            if isinstance(content, str) and content:
                                yield LLMStreamChunk(kind="text_delta", text=content)
                            raw_tool_calls = delta.get("tool_calls")
                            if isinstance(raw_tool_calls, list) and raw_tool_calls:
                                tool_acc.feed(raw_tool_calls)

                        choice_finish = choice.get("finish_reason")
                        if isinstance(choice_finish, str) and choice_finish:
                            finish_reason = choice_finish

            for tc_chunk in tool_acc.flush():
                yield tc_chunk

            status = "success"
            if finish_reason:
                yield LLMStreamChunk(kind="finish", finish_reason=finish_reason)
        except asyncio.CancelledError:
            status = "aborted"
            raise
        except AgentUpstreamError:
            status = "error"
            raise
        except httpx.HTTPError as exc:
            status = "error"
            logger.warning(f"调用上游 LLM 失败 endpoint={endpoint}: {exc}")
            raise AgentUpstreamError(f"上游模型请求失败: {exc}", status_code=502, detail=str(exc)) from exc
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            try:
                await asyncio.shield(
                    record_ai_usage_log(
                        model_config=model_config,
                        usage_ctx=usage_ctx,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        latency_ms=latency_ms,
                        status=status,
                    )
                )
            except Exception as log_exc:
                logger.exception(f"写入 ai_usage_log 失败 [trace_id={usage_ctx.trace_id}]: {log_exc}")
