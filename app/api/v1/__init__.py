from fastapi import APIRouter

from app.core.dependency import DependAuth, DependPermission

from .agent import agent_router, ai_analytics_router, ai_model_router
from .apis import apis_router
from .auditlog import auditlog_router
from .backups import backups_router
from .base import base_router
from .configs import configs_router
from .depts import depts_router
from .dicts import dicts_router
from .errorlog import errorlog_router
from .files import files_router
from .jobs import jobs_router
from .loginlog import loginlog_router
from .menus import menus_router
from .monitor import monitor_router
from .notices import notices_router
from .notify import notify_router
from .online import online_router
from .operatelog import operatelog_router
from .posts import posts_router
from .roles import roles_router
from .site import site_router
from .users import user_preferences_router, users_router

v1_router = APIRouter()

v1_router.include_router(base_router, prefix="/base")
v1_router.include_router(users_router, prefix="/user", dependencies=[DependPermission])
v1_router.include_router(user_preferences_router, prefix="/user")
v1_router.include_router(roles_router, prefix="/role", dependencies=[DependPermission])
v1_router.include_router(menus_router, prefix="/menu", dependencies=[DependPermission])
v1_router.include_router(apis_router, prefix="/api", dependencies=[DependPermission])
v1_router.include_router(depts_router, prefix="/dept", dependencies=[DependPermission])
v1_router.include_router(posts_router, prefix="/post", dependencies=[DependPermission])
v1_router.include_router(dicts_router, prefix="/dict")
v1_router.include_router(configs_router, prefix="/config", dependencies=[DependPermission])
v1_router.include_router(site_router, prefix="/site")
v1_router.include_router(files_router, prefix="/file")
v1_router.include_router(notices_router, prefix="/notice")
v1_router.include_router(notify_router, prefix="/notify")
v1_router.include_router(jobs_router, prefix="/job", dependencies=[DependPermission])
v1_router.include_router(backups_router, prefix="/backup", dependencies=[DependPermission])
v1_router.include_router(online_router, prefix="/online", dependencies=[DependPermission])
v1_router.include_router(loginlog_router, prefix="/loginlog", dependencies=[DependPermission])
v1_router.include_router(operatelog_router, prefix="/operatelog", dependencies=[DependPermission])
v1_router.include_router(errorlog_router, prefix="/errorlog", dependencies=[DependPermission])
v1_router.include_router(auditlog_router, prefix="/auditlog", dependencies=[DependPermission])
v1_router.include_router(monitor_router, prefix="/monitor", dependencies=[DependPermission])
v1_router.include_router(ai_model_router, prefix="/ai-model", dependencies=[DependPermission])
v1_router.include_router(ai_analytics_router, prefix="/ai-analytics", dependencies=[DependPermission])
v1_router.include_router(agent_router, prefix="/agent", dependencies=[DependAuth])
