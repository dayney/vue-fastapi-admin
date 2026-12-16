import type { App, Directive } from 'vue'
import { usePermissionStore } from '@/stores'

function updateElementPermission(el: HTMLElement, value: string | string[] | undefined): void {
  if (!value || (Array.isArray(value) && value.length === 0)) {
    throw new Error('v-permission directive requires a permission code, e.g. v-permission="\'system:user:create\'"')
  }
  const permissionStore = usePermissionStore()
  if (!permissionStore.hasPermission(value)) {
    el.parentElement?.removeChild(el)
  }
}

export const permissionDirective: Directive<HTMLElement, string | string[]> = {
  mounted(el, binding) {
    updateElementPermission(el, binding.value)
  },
  updated(el, binding) {
    updateElementPermission(el, binding.value)
  },
}

export function setupDirectives(app: App): void {
  app.directive('permission', permissionDirective)
}
