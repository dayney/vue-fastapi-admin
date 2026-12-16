from typing import Any

__all__ = [
    "BOOTSTRAP_ADVISORY_LOCK_KEY",
    "ControlSeedSpec",
    "DEFAULT_PAGE_CONTROLS",
    "PageSeedSpec",
    "SYSTEM_PAGES",
    "bootstrap_initial_data",
    "run_bootstrap",
    "seed_initial_apis",
    "seed_initial_menus",
    "seed_initial_roles",
    "seed_initial_superuser",
]

_BOOTSTRAP_EXPORTS = {
    "BOOTSTRAP_ADVISORY_LOCK_KEY",
    "bootstrap_initial_data",
    "run_bootstrap",
    "seed_initial_apis",
    "seed_initial_roles",
    "seed_initial_superuser",
}

_MENU_SEED_EXPORTS = {
    "ControlSeedSpec",
    "DEFAULT_PAGE_CONTROLS",
    "PageSeedSpec",
    "SYSTEM_PAGES",
    "seed_initial_menus",
}


def __getattr__(name: str) -> Any:
    """延迟导出种子符号，避免 python -m app.seeds.bootstrap 触发 runpy 预加载告警。"""
    if name in _BOOTSTRAP_EXPORTS:
        from app.seeds import bootstrap

        return getattr(bootstrap, name)
    if name in _MENU_SEED_EXPORTS:
        from app.seeds import menu_seed

        return getattr(menu_seed, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
