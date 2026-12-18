import base64
import html
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security import LoginCaptcha

# 排除易混淆字符 0/O/1/I/l
_CAPTCHA_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_TEXT_COLORS = ("#1d4ed8", "#0f766e", "#7c2d12", "#6d28d9", "#be123c")
_LINE_COLORS = ("#93c5fd", "#99f6e4", "#fdba74", "#c4b5fd", "#fda4af")


def generate_captcha_code(length: int = 4) -> str:
    """生成指定长度的字母数字验证码文本（排除易混淆字符）。"""
    if length <= 0:
        raise ValueError("验证码长度必须大于 0")
    return "".join(secrets.choice(_CAPTCHA_ALPHABET) for _ in range(length))


def render_captcha_svg(code: str, *, width: int = 128, height: int = 42) -> str:
    """使用纯 Python 渲染带干扰线与噪点的 SVG 图形验证码字符串。"""
    escaped_chars = [html.escape(ch) for ch in code]
    lines: list[str] = []
    for _ in range(5):
        x1 = secrets.randbelow(width // 2)
        y1 = secrets.randbelow(height)
        x2 = width // 2 + secrets.randbelow(width // 2)
        y2 = secrets.randbelow(height)
        color = secrets.choice(_LINE_COLORS)
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.4" opacity="0.85"/>'
        )

    dots: list[str] = []
    for _ in range(24):
        cx = secrets.randbelow(width)
        cy = secrets.randbelow(height)
        r = 1 + secrets.randbelow(2)
        color = secrets.choice(_LINE_COLORS)
        dots.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}" opacity="0.7"/>')

    step = width // (len(escaped_chars) + 1)
    chars_svg: list[str] = []
    for idx, ch in enumerate(escaped_chars, start=1):
        x = idx * step - 4 + secrets.randbelow(5)
        y = height // 2 + 8 + secrets.randbelow(5) - 2
        angle = secrets.randbelow(37) - 18
        color = secrets.choice(_TEXT_COLORS)
        chars_svg.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-family="monospace, sans-serif" '
            f'font-size="24" font-weight="700" transform="rotate({angle} {x} {y})">{ch}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" rx="6" fill="#f8fafc"/>'
        f"{''.join(lines)}{''.join(dots)}{''.join(chars_svg)}"
        f"</svg>"
    )


def svg_to_data_uri(svg: str) -> str:
    """将 SVG 字符串编码为 Base64 Data URI。"""
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


async def create_captcha(session: AsyncSession, *, ttl_seconds: int = 300) -> tuple[str, str]:
    """生成 4 位图形验证码并写入 LoginCaptcha 表（默认有效期 5 分钟），返回 (captcha_id, svg_data_uri)。"""
    captcha_id = secrets.token_hex(16)
    code = generate_captcha_code(4)
    now = datetime.now(timezone.utc)
    record = LoginCaptcha(
        captcha_id=captcha_id,
        code=code,
        expires_at=now + timedelta(seconds=ttl_seconds),
        used=False,
    )
    session.add(record)
    await session.flush()
    svg = render_captcha_svg(code)
    return captcha_id, svg_to_data_uri(svg)


async def verify_captcha(session: AsyncSession, captcha_id: str, code: str) -> None:
    """一次性消费并 Fail-Fast 校验图形验证码，无效、过期或不匹配时直接抛出 HTTPException(400)。"""
    clean_id = captcha_id.strip() if captcha_id else ""
    clean_code = code.strip() if code else ""
    if not clean_id or not clean_code:
        raise HTTPException(status_code=400, detail="请提供图形验证码")

    record = await session.scalar(select(LoginCaptcha).where(LoginCaptcha.captcha_id == clean_id))
    if record is None:
        raise HTTPException(status_code=400, detail="验证码不存在或已失效")
    if record.used:
        raise HTTPException(status_code=400, detail="验证码已使用，请刷新重试")

    # 无论过期或校验成功与否，立即标记为已消费，杜绝暴力枚举重放
    record.used = True
    await session.flush()

    if record.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="验证码已过期，请刷新重试")
    if clean_code.upper() != record.code.upper():
        raise HTTPException(status_code=400, detail="验证码错误")
