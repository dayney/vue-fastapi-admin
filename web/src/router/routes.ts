import type { AppRouteRecord } from '@/types/router'

export const Layout = () => import('@/layout/index.vue')

export const basicRoutes: AppRouteRecord[] = [
  {
    path: '/',
    redirect: '/workbench',
    meta: { order: 0 },
  },
  {
    name: 'WorkbenchRoot',
    path: '/workbench',
    component: Layout,
    meta: { order: 1, titleKey: 'routes.workbench', icon: 'icon-park-outline:workbench' },
    children: [
      {
        path: '',
        component: () => import('@/views/workbench/index.vue'),
        name: 'Workbench',
        meta: {
          titleKey: 'routes.workbench',
          icon: 'icon-park-outline:workbench',
          affix: true,
        },
      },
    ],
  },
  {
    name: 'ProfileRoot',
    path: '/profile',
    component: Layout,
    isHidden: true,
    meta: { order: 99, isHidden: true },
    children: [
      {
        path: '',
        component: () => import('@/views/profile/index.vue'),
        name: 'Profile',
        meta: {
          titleKey: 'routes.profile',
          icon: 'mdi:account-circle-outline',
          affix: true,
        },
      },
    ],
  },
  {
    name: 'RoleAuthorizeRoot',
    path: '/system/role/authorize',
    component: Layout,
    isHidden: true,
    meta: { isHidden: true },
    children: [
      {
        path: ':id',
        name: 'RoleAuthorize',
        component: () => import('@/views/system/role/authorize/index.vue'),
        meta: {
          titleKey: 'routes.roleAuthorize',
          icon: 'carbon:user-role',
        },
      },
    ],
  },
  {
    name: 'ErrorPage',
    path: '/error-page',
    component: Layout,
    redirect: '/error-page/404',
    meta: {
      titleKey: 'routes.errorPage',
      icon: 'mdi:alert-circle-outline',
      order: 99,
    },
    children: [
      {
        name: 'ERROR-401',
        path: '401',
        component: () => import('@/views/error-page/401.vue'),
        meta: {
          title: '401',
          icon: 'material-symbols:authenticator',
        },
      },
      {
        name: 'ERROR-403',
        path: '403',
        component: () => import('@/views/error-page/403.vue'),
        meta: {
          title: '403',
          icon: 'solar:forbidden-circle-line-duotone',
        },
      },
      {
        name: 'ERROR-404',
        path: '404',
        component: () => import('@/views/error-page/404.vue'),
        meta: {
          title: '404',
          icon: 'tabler:error-404',
        },
      },
      {
        name: 'ERROR-500',
        path: '500',
        component: () => import('@/views/error-page/500.vue'),
        meta: {
          title: '500',
          icon: 'clarity:rack-server-outline-alerted',
        },
      },
    ],
  },
  {
    name: '403',
    path: '/403',
    component: () => import('@/views/error-page/403.vue'),
    isHidden: true,
  },
  {
    name: '404',
    path: '/404',
    component: () => import('@/views/error-page/404.vue'),
    isHidden: true,
  },
  {
    name: 'Login',
    path: '/login',
    component: () => import('@/views/login/index.vue'),
    isHidden: true,
    meta: {
      titleKey: 'routes.login',
      isHidden: true,
    },
  },
]

export const NOT_FOUND_ROUTE: AppRouteRecord = {
  name: 'NotFound',
  path: '/:pathMatch(.*)*',
  redirect: '/404',
  isHidden: true,
}

export const EMPTY_ROUTE: AppRouteRecord = {
  name: 'Empty',
  path: '/:pathMatch(.*)*',
  component: null,
}

export const vueModules = import.meta.glob('/src/views/**/index.vue')
