import type { Component } from 'vue'
import type { MenuType } from './system'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    titleKey?: string
    icon?: string
    order?: number
    keepAlive?: boolean
    affix?: boolean
    isHidden?: boolean
    componentName?: string
  }
}

export interface AppRouteRecord {
  name?: string
  path: string
  component?: Component | (() => Promise<unknown>) | null
  redirect?: string
  isHidden?: boolean
  meta?: {
    title?: string
    titleKey?: string
    icon?: string
    order?: number
    keepAlive?: boolean
    affix?: boolean
    isHidden?: boolean
    componentName?: string
  }
  children?: AppRouteRecord[]
}

export interface MenuTreeNode {
  id: number
  name: string
  path: string
  menu_type: MenuType
  icon?: string | null
  sort?: number
  /** @deprecated 兼容旧测试夹具，后端已统一返回 sort */
  order?: number
  parent_id: number
  status?: number
  /** @deprecated 兼容旧测试夹具，后端已统一返回 status */
  is_active?: boolean
  is_hidden: boolean
  component: string
  component_name?: string | null
  keepalive: boolean
  always_show?: boolean
  is_builtin?: boolean
  redirect?: string | null
  perms?: string | null
  children?: MenuTreeNode[]
}
