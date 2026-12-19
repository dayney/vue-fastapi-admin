/**
 * 静态路由路径与菜单中文标题映射表（未命中时直接展示后端返回的原始名称）
 */
const MENU_TITLE_MAP: Record<string, string> = {
  '/workbench': '工作台',
  '/profile': '个人中心',
  '/system': '系统管理',
  '/system/user': '用户管理',
  user: '用户管理',
  '/system/dept': '部门管理',
  dept: '部门管理',
  '/system/post': '岗位管理',
  post: '岗位管理',
  '/system/role': '角色管理',
  role: '角色管理',
  '/system/menu': '菜单管理',
  menu: '菜单管理',
  '/system/api': 'API 管理',
  api: 'API 管理',
  '/system/dict': '字典管理',
  dict: '字典管理',
  '/system/config': '参数配置',
  config: '参数配置',
  '/system/site': '站点配置',
  site: '站点配置',
  '/system/file': '文件管理',
  file: '文件管理',
  '/system/notice': '通知公告',
  notice: '通知公告',
  '/system/job': '定时任务',
  job: '定时任务',
  '/system/backup': '数据库备份',
  backup: '数据库备份',
  '/system/online': '在线用户',
  online: '在线用户',
  '/system/monitor': '系统监控',
  monitor: '系统监控',
  '/system/loginlog': '登录日志',
  loginlog: '登录日志',
  '/system/operatelog': '操作日志',
  operatelog: '操作日志',
  '/system/auditlog': '审计日志',
  auditlog: '审计日志',
  '/system/errorlog': '异常日志',
  errorlog: '异常日志',
  '/system/ai-model': 'AI 模型管理',
  'ai-model': 'AI 模型管理',
  '/system/ai-analytics': 'AI 用量分析',
  'ai-analytics': 'AI 用量分析',
  '/top-menu': '一级菜单',
}

export function resolveRouteTitle(
  meta?: { title?: string; titleKey?: string },
  path?: string,
): string {
  if (path && MENU_TITLE_MAP[path]) {
    return MENU_TITLE_MAP[path]
  }
  if (meta?.title) {
    return meta.title
  }
  if (meta?.titleKey) {
    return meta.titleKey
  }
  return ''
}
