from enum import Enum, IntEnum, StrEnum


class EnumBase(Enum):
    @classmethod
    def get_member_values(cls):
        return [item.value for item in cls._member_map_.values()]

    @classmethod
    def get_member_names(cls):
        return [name for name in cls._member_names_]


class MethodType(StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"
    PATCH = "PATCH"


class MenuType(StrEnum):
    """前端菜单与控件资源类型枚举。"""

    CATALOG = "catalog"  # 目录
    MENU = "menu"  # 菜单页面
    BUTTON = "button"  # 按钮控件
    TAB = "tab"  # 页签控件


class CommonStatus(IntEnum):
    """通用状态枚举（与字典 common_status 对齐）。"""

    NORMAL = 0  # 正常/启用
    DISABLED = 1  # 停用


class UserSex(IntEnum):
    """用户性别枚举（与字典 system_user_sex 对齐）。"""

    UNKNOWN = 0  # 未知
    MALE = 1  # 男
    FEMALE = 2  # 女


class DataScope(IntEnum):
    """角色数据权限范围枚举（与字典 system_data_scope 对齐）。"""

    ALL = 1  # 全部数据权限
    CUSTOM = 2  # 自定数据权限
    DEPT = 3  # 本部门数据权限
    DEPT_AND_CHILD = 4  # 本部门及以下数据权限
    SELF = 5  # 仅本人数据权限


class NoticeType(IntEnum):
    """通知公告类型枚举（与字典 system_notice_type 对齐）。"""

    NOTICE = 1  # 通知
    ANNOUNCEMENT = 2  # 公告


class LoginType(IntEnum):
    """登录日志类型枚举（与字典 system_login_type 对齐）。"""

    LOGIN = 1  # 登录
    LOGOUT = 2  # 登出
    FORCE_LOGOUT = 3  # 强制下线
    TOKEN_EXPIRED = 4  # 令牌过期


class LoginResult(IntEnum):
    """登录结果枚举（与字典 system_login_result 对齐）。"""

    SUCCESS = 0  # 成功
    BAD_CREDENTIALS = 1  # 密码错误
    USER_DISABLED = 2  # 账号停用
    USER_LOCKED = 3  # 账号锁定
    CAPTCHA_ERROR = 4  # 验证码错误
    USER_EXPIRED = 5  # 账号过期
    MAINTENANCE = 6  # 维护模式拦截


class OperateType(IntEnum):
    """业务操作类型枚举（与字典 system_operate_type 对齐）。"""

    OTHER = 0  # 其他
    CREATE = 1  # 新增
    UPDATE = 2  # 修改
    DELETE = 3  # 删除
    EXPORT = 4  # 导出
    IMPORT = 5  # 导入
    GRANT = 6  # 授权
    FORCE_LOGOUT = 7  # 强退
    CLEAN = 8  # 清空


class JobStatus(IntEnum):
    """定时任务与执行状态枚举（与字典 infra_job_status 对齐）。"""

    NORMAL = 0  # 正常
    PAUSED = 1  # 暂停
    RUNNING = 2  # 执行中
    SUCCESS = 3  # 成功
    FAILED = 4  # 失败


class BackupStatus(IntEnum):
    """数据库备份状态枚举（与字典 infra_backup_status 对齐）。"""

    RUNNING = 0  # 备份中
    SUCCESS = 1  # 成功
    FAILED = 2  # 失败


class ConfigValueType(StrEnum):
    """系统参数值类型枚举（与字典 infra_config_type 对齐）。"""

    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    JSON = "json"


class ErrorProcessStatus(IntEnum):
    """异常日志处理状态枚举。"""

    UNPROCESSED = 0  # 未处理
    PROCESSED = 1  # 已处理
    IGNORED = 2  # 已忽略
