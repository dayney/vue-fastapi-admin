from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Menu, Role, User, role_menu, user_role
from app.models.enums import CommonStatus

SENSITIVE_USER_VIEW_PERM = "system:user:sensitive"


def mask_phone(phone: str | None) -> str | None:
    """对手机号进行脱敏处理（11 位保留前 3 后 4，其余非空长度按规则脱敏）。"""
    if not phone:
        return phone
    length = len(phone)
    if length == 11:
        return f"{phone[:3]}****{phone[-4:]}"
    if length > 4:
        return f"{phone[:2]}****{phone[-2:]}"
    if length > 1:
        return f"{phone[0]}{'*' * (length - 1)}"
    return "*"


def mask_email(email: str | None) -> str | None:
    """对邮箱地址进行脱敏处理（保留首字符与 @ 后域名，如 a***@domain.com）。"""
    if not email:
        return email
    if "@" in email:
        local, domain = email.split("@", 1)
        if local:
            return f"{local[0]}***@{domain}"
        return f"***@{domain}"
    if len(email) > 1:
        return f"{email[0]}***"
    return "*"


async def has_sensitive_view_perm(session: AsyncSession, user: User) -> bool:
    """判断当前用户是否具备查看敏感明文（phone/email）的权限。"""
    if user.is_superuser:
        return True

    stmt = (
        select(Menu.id)
        .join(role_menu, Menu.id == role_menu.c.menu_id)
        .join(Role, Role.id == role_menu.c.role_id)
        .join(user_role, Role.id == user_role.c.role_id)
        .where(
            user_role.c.user_id == user.id,
            Role.deleted_at.is_(None),
            Role.status == CommonStatus.NORMAL.value,
            Menu.perms == SENSITIVE_USER_VIEW_PERM,
            Menu.status == CommonStatus.NORMAL.value,
        )
        .limit(1)
    )
    matched_id = await session.scalar(stmt)
    return matched_id is not None
