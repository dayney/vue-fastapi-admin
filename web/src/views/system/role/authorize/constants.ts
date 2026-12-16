import type { PermTabOption } from '@/composables/usePermission'

export const AUTHORIZE_TABS: readonly PermTabOption[] = [
  {
    name: 'menu',
    labelKey: 'views.roleAuthorize.tabMenu',
    perm: 'system:role:tab:menu',
  },
  {
    name: 'api',
    labelKey: 'views.roleAuthorize.tabApi',
    perm: 'system:role:tab:api',
  },
]
