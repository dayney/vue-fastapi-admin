import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/router/routes', () => ({
  basicRoutes: [],
  Layout: { name: 'MockLayout' },
  vueModules: {
    '/src/views/system/user/index.vue': async () => ({}),
    '/src/views/top-menu/index.vue': async () => ({}),
  },
}))

import { buildDynamicRoutes, usePermissionStore } from '@/stores/permission'
import { useUserStore } from '@/stores/user'
import type { MenuTreeNode } from '@/types/router'

describe('Permission Store & 动态路由构建', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('超级用户应直接放行任意权限码，普通用户严格遵循 any/all 模式', () => {
    const userStore = useUserStore()
    const permissionStore = usePermissionStore()

    permissionStore.accessPerms = ['system:user:create', 'system:user:update']
    expect(permissionStore.hasPermission('system:user:create')).toBe(true)
    expect(permissionStore.hasPermission('system:user:delete')).toBe(false)
    expect(permissionStore.hasPermission(['system:user:delete', 'system:user:update'], 'any')).toBe(true)
    expect(permissionStore.hasPermission(['system:user:delete', 'system:user:update'], 'all')).toBe(false)

    userStore.setUserInfo({ is_superuser: true })
    expect(permissionStore.hasPermission('system:user:delete')).toBe(true)
    expect(permissionStore.hasPermission(['any:perm', 'other:perm'], 'all')).toBe(true)
  })

  it('buildDynamicRoutes 应正确区分目录树与顶级直挂菜单', () => {
    const mockMenus: MenuTreeNode[] = [
      {
        id: 1,
        name: '系统管理',
        path: '/system',
        menu_type: 'catalog',
        icon: 'carbon:gui-management',
        order: 1,
        parent_id: 0,
        is_active: true,
        is_hidden: false,
        component: 'Layout',
        keepalive: false,
        redirect: '/system/user',
        children: [
          {
            id: 2,
            name: '用户管理',
            path: 'user',
            menu_type: 'menu',
            icon: 'material-symbols:person-outline-rounded',
            order: 1,
            parent_id: 1,
            is_active: true,
            is_hidden: false,
            component: '/system/user',
            keepalive: false,
          },
        ],
      },
      {
        id: 3,
        name: '一级菜单',
        path: '/top-menu',
        menu_type: 'menu',
        icon: 'material-symbols:featured-play-list-outline',
        order: 2,
        parent_id: 0,
        is_active: true,
        is_hidden: false,
        component: '/top-menu',
        keepalive: false,
      },
    ]

    const routes = buildDynamicRoutes(mockMenus)
    expect(routes).toHaveLength(2)
    expect(routes[0]?.path).toBe('/system')
    expect(routes[0]?.children?.[0]?.path).toBe('user')
    expect(routes[1]?.path).toBe('/top-menu')
    expect(routes[1]?.children?.[0]?.name).toBe('一级菜单Default')
    expect(routes[1]?.children?.[0]?.path).toBe('')
  })
})
