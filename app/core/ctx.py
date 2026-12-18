import contextvars

from starlette.background import BackgroundTasks

CTX_USER_ID: contextvars.ContextVar[int] = contextvars.ContextVar("user_id", default=0)
CTX_BG_TASKS: contextvars.ContextVar[BackgroundTasks | None] = contextvars.ContextVar("bg_task", default=None)
CTX_TRACE_ID: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")
CTX_CLIENT_IP: contextvars.ContextVar[str] = contextvars.ContextVar("client_ip", default="")
CTX_USER_AGENT: contextvars.ContextVar[str] = contextvars.ContextVar("user_agent", default="")
