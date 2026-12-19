import type { PermTabOption } from '@/composables/usePermission'

export const AUTHORIZE_TABS: readonly PermTabOption[] = [
  {
    name: 'menu',
    labelKey: '菜单与控件权限',
    perm: 'system:role:tab:menu',
  },
  {
    name: 'api',
    labelKey: '接口权限',
    perm: 'system:role:tab:api',
  },
  {
    name: 'dataScope',
    labelKey: '数据权限',
    perm: 'system:role:authorize',
  },
  {
    name: 'members',
    labelKey: '角色成员',
    perm: 'system:role:authorize',
  },
]
