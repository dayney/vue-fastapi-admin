import { usePermissionStore } from '@/store'

/**
 * 统一前端控件（按钮 / Tab 页签）权限校验封装
 */
export function usePermission() {
  const permissionStore = usePermissionStore()

  function hasPerm(code, mode = 'any') {
    if (!code) {
      throw new Error('缺少权限标识参数，例如：hasPerm("system:user:create")')
    }
    return permissionStore.hasPermission(code, mode)
  }

  function filterPermTabs(tabConfigs = []) {
    return tabConfigs.filter((tab) => !tab.perm || hasPerm(tab.perm))
  }

  return {
    hasPerm,
    filterPermTabs,
  }
}
