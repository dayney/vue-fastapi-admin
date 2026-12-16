import { usePermissionStore } from '@/stores'

export interface PermTabOption {
  name: string
  labelKey: string
  perm: string
}

export function usePermission() {
  const permissionStore = usePermissionStore()

  function hasPerm(code: string | string[], mode: 'any' | 'all' = 'any'): boolean {
    return permissionStore.hasPermission(code, mode)
  }

  function filterPermTabs<T extends { perm?: string }>(tabs: readonly T[]): T[] {
    return tabs.filter((tab) => !tab.perm || hasPerm(tab.perm))
  }

  return {
    hasPerm,
    filterPermTabs,
  }
}
