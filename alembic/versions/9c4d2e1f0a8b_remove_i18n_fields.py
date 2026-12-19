"""remove default locale config

Revision ID: 9c4d2e1f0a8b
Revises: 374065fe8baa
Create Date: 2026-12-19 21:22:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9c4d2e1f0a8b"
down_revision: Union[str, Sequence[str], None] = "374065fe8baa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """移除默认语言系统配置（保留数据字典 label_i18n 列）。"""
    op.execute("DELETE FROM sys_config WHERE config_key = 'site.default_locale'")


def downgrade() -> None:
    """恢复默认语言系统配置。"""
    op.execute(
        """
        INSERT INTO sys_config (category, type, name, config_key, value, value_type, is_builtin, is_public, visible)
        SELECT 'site', 'builtin', '默认语言', 'site.default_locale', 'zh-CN', 'string', true, true, true
        WHERE NOT EXISTS (SELECT 1 FROM sys_config WHERE config_key = 'site.default_locale')
        """
    )
