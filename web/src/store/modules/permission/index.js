import { shallowRef } from 'vue'
import { defineStore } from 'pinia'
import { basicRoutes, vueModules } from '@/router/routes'
import Layout from '@/layout/index.vue'
import { useUserStore } from '@/store'
import api from '@/api'

// * 后端路由相关函数
// 递归将后端树形菜单构建为前端 Vue Router 路由配置
function buildMenuNode(item) {
  const isCatalog = item.menu_type === 'catalog' || (item.children && item.children.length > 0)
  if (isCatalog) {
    return {
      name: item.name,
      path: item.path,
      component: shallowRef(Layout),
      isHidden: item.is_hidden,
      redirect: item.redirect,
      meta: {
        title: item.name,
        icon: item.icon,
        order: item.order,
        keepAlive: item.keepalive,
      },
      children: (item.children || []).map((child) => buildMenuNode(child)),
    }
  }

  return {
    name: item.name,
    path: item.path,
    component: vueModules[`/src/views${item.component}/index.vue`],
    isHidden: item.is_hidden,
    meta: {
      title: item.name,
      icon: item.icon,
      order: item.order,
      keepAlive: item.keepalive,
    },
  }
}

function buildRoutes(routes = []) {
  return routes.map((e) => {
    const hasChildren = e.children && e.children.length > 0
    if (hasChildren || e.menu_type === 'catalog') {
      return buildMenuNode(e)
    }

    // 顶级直挂页面菜单，包裹一层 Layout 默认子路由
    return {
      name: e.name,
      path: e.path,
      component: shallowRef(Layout),
      isHidden: e.is_hidden,
      redirect: e.redirect,
      meta: {
        title: e.name,
        icon: e.icon,
        order: e.order,
        keepAlive: e.keepalive,
      },
      children: [
        {
          name: `${e.name}Default`,
          path: '',
          component: vueModules[`/src/views${e.component}/index.vue`],
          isHidden: true,
          meta: {
            title: e.name,
            icon: e.icon,
            order: e.order,
            keepAlive: e.keepalive,
          },
        },
      ],
    }
  })
}

export const usePermissionStore = defineStore('permission', {
  state() {
    return {
      accessRoutes: [],
      accessPerms: [],
    }
  },
  getters: {
    routes() {
      return basicRoutes.concat(this.accessRoutes)
    },
    menus() {
      return this.routes.filter((route) => route.name && !route.isHidden)
    },
    perms() {
      return this.accessPerms
    },
  },
  actions: {
    async generateRoutes() {
      const res = await api.getUserMenu() // 调用接口获取后端传来的菜单路由
      this.accessRoutes = buildRoutes(res.data) // 处理成前端路由格式
      return this.accessRoutes
    },
    async getAccessPerms() {
      const res = await api.getUserPerms()
      this.accessPerms = res.data || []
      return this.accessPerms
    },
    hasPermission(code, mode = 'any') {
      const userStore = useUserStore()
      if (userStore.isSuperUser) {
        return true
      }
      if (Array.isArray(code)) {
        return mode === 'all'
          ? code.every((item) => this.accessPerms.includes(item))
          : code.some((item) => this.accessPerms.includes(item))
      }
      return this.accessPerms.includes(code)
    },
    resetPermission() {
      this.$reset()
    },
  },
})
