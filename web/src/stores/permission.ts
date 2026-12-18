import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '@/api'
import type { AppRouteRecord, MenuTreeNode } from '@/types/router'
import { basicRoutes, Layout, vueModules } from '@/router/routes'
import { useUserStore } from './user'

export function resolveViewComponent(componentPath: string) {
  return vueModules[`/src/views${componentPath}/index.vue`]
}

export function buildMenuNode(item: MenuTreeNode): AppRouteRecord {
  const isCatalog = item.menu_type === 'catalog' || Boolean(item.children?.length)
  const sortOrder = item.sort ?? item.order
  if (isCatalog) {
    return {
      name: item.name,
      path: item.path,
      component: Layout,
      isHidden: item.is_hidden,
      redirect: item.redirect || undefined,
      meta: {
        title: item.name,
        icon: item.icon || undefined,
        order: sortOrder,
        keepAlive: item.keepalive,
        isHidden: item.is_hidden,
        componentName: item.component_name || undefined,
      },
      children: (item.children ?? []).map((child) => buildMenuNode(child)),
    }
  }

  return {
    name: item.name,
    path: item.path,
    component: resolveViewComponent(item.component),
    isHidden: item.is_hidden,
    meta: {
      title: item.name,
      icon: item.icon || undefined,
      order: sortOrder,
      keepAlive: item.keepalive,
      isHidden: item.is_hidden,
      componentName: item.component_name || undefined,
    },
  }
}

export function buildDynamicRoutes(nodes: MenuTreeNode[]): AppRouteRecord[] {
  return nodes.map((item) => {
    const hasChildren = Boolean(item.children?.length)
    if (hasChildren || item.menu_type === 'catalog') {
      return buildMenuNode(item)
    }

    const sortOrder = item.sort ?? item.order
    // 顶级直挂页面菜单，包裹一层 Layout 默认子路由
    return {
      name: item.name,
      path: item.path,
      component: Layout,
      isHidden: item.is_hidden,
      redirect: item.redirect || undefined,
      meta: {
        title: item.name,
        icon: item.icon || undefined,
        order: sortOrder,
        keepAlive: item.keepalive,
        isHidden: item.is_hidden,
        componentName: item.component_name || undefined,
      },
      children: [
        {
          name: `${item.name}Default`,
          path: '',
          component: resolveViewComponent(item.component),
          isHidden: true,
          meta: {
            title: item.name,
            icon: item.icon || undefined,
            order: sortOrder,
            keepAlive: item.keepalive,
            isHidden: true,
            componentName: item.component_name || undefined,
          },
        },
      ],
    }
  })
}

export const usePermissionStore = defineStore('permission', () => {
  const accessRoutes = ref<AppRouteRecord[]>([])
  const accessPerms = ref<string[]>([])

  const routes = computed<AppRouteRecord[]>(() => [...basicRoutes, ...accessRoutes.value])
  const menus = computed<AppRouteRecord[]>(() =>
    routes.value.filter((route) => Boolean(route.name) && !route.isHidden && !route.meta?.isHidden),
  )

  async function generateRoutes(): Promise<AppRouteRecord[]> {
    const res = await authApi.getUserMenu()
    accessRoutes.value = buildDynamicRoutes(res.data)
    return accessRoutes.value
  }

  async function getAccessPerms(): Promise<string[]> {
    const res = await authApi.getUserPerms()
    accessPerms.value = res.data
    return accessPerms.value
  }

  function hasPermission(code: string | string[], mode: 'any' | 'all' = 'any'): boolean {
    const userStore = useUserStore()
    if (userStore.isSuperUser) {
      return true
    }
    if (Array.isArray(code)) {
      return mode === 'all'
        ? code.every((item) => accessPerms.value.includes(item))
        : code.some((item) => accessPerms.value.includes(item))
    }
    return accessPerms.value.includes(code)
  }

  function resetPermission(): void {
    accessRoutes.value = []
    accessPerms.value = []
  }

  return {
    accessRoutes,
    accessPerms,
    routes,
    menus,
    generateRoutes,
    getAccessPerms,
    hasPermission,
    resetPermission,
  }
})
