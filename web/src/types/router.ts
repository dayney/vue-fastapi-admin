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
  }
  children?: AppRouteRecord[]
}

export interface MenuTreeNode {
  id: number
  name: string
  path: string
  menu_type: MenuType
  icon?: string | null
  order: number
  parent_id: number
  is_active: boolean
  is_hidden: boolean
  component: string
  keepalive: boolean
  redirect?: string | null
  perms?: string | null
  children?: MenuTreeNode[]
}
