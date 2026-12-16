import type { App } from 'vue'
import { createRouter, createWebHashHistory, createWebHistory, type RouteRecordRaw } from 'vue-router'
import type { AppRouteRecord } from '@/types/router'
import { usePermissionStore, useUserStore } from '@/stores'
import { getToken } from '@/utils/auth'
import { setupRouterGuard } from './guard'
import { basicRoutes, EMPTY_ROUTE, NOT_FOUND_ROUTE } from './routes'

const isHash = import.meta.env.VITE_USE_HASH === 'true'

export const router = createRouter({
  history: isHash ? createWebHashHistory('/') : createWebHistory('/'),
  routes: basicRoutes as unknown as RouteRecordRaw[],
  scrollBehavior: () => ({ left: 0, top: 0 }),
})

function collectRouteNames(routes: AppRouteRecord[]): string[] {
  const names: string[] = []
  for (const route of routes) {
    if (route.name) {
      names.push(route.name)
    }
    if (route.children?.length) {
      names.push(...collectRouteNames(route.children))
    }
  }
  return names
}

export function resetRouter(): void {
  const basicNames = new Set(collectRouteNames(basicRoutes))
  for (const route of router.getRoutes()) {
    if (route.name && !basicNames.has(String(route.name))) {
      router.removeRoute(route.name)
    }
  }
}

export async function toLogin() {
  const currentRoute = router.currentRoute.value
  const currentPath = currentRoute.path
  if (currentPath === '/login') return
  await router.replace({
    path: '/login',
    query: currentPath && currentPath !== '/' ? { redirect: currentPath } : undefined,
  })
}

export async function addDynamicRoutes(): Promise<void> {
  const token = getToken()
  if (!token) {
    if (EMPTY_ROUTE.name && !router.hasRoute(EMPTY_ROUTE.name)) {
      router.addRoute(EMPTY_ROUTE as unknown as RouteRecordRaw)
    }
    return
  }

  const userStore = useUserStore()
  const permissionStore = usePermissionStore()
  try {
    if (!userStore.userId) {
      await userStore.getUserInfo()
    }
    const accessRoutes = await permissionStore.generateRoutes()
    await permissionStore.getAccessPerms()
    for (const route of accessRoutes) {
      if (route.name && !router.hasRoute(route.name)) {
        router.addRoute(route as unknown as RouteRecordRaw)
      }
    }
    if (EMPTY_ROUTE.name && router.hasRoute(EMPTY_ROUTE.name)) {
      router.removeRoute(EMPTY_ROUTE.name)
    }
    if (NOT_FOUND_ROUTE.name && router.hasRoute(NOT_FOUND_ROUTE.name)) {
      router.removeRoute(NOT_FOUND_ROUTE.name)
    }
    router.addRoute(NOT_FOUND_ROUTE as unknown as RouteRecordRaw)
  } catch (error) {
    console.error('Failed to load dynamic routes:', error)
    await userStore.logout()
  }
}

export async function setupRouter(app: App): Promise<void> {
  await addDynamicRoutes()
  setupRouterGuard(router)
  app.use(router)
}
