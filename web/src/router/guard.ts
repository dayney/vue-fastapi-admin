import type { Router } from 'vue-router'
import { useDictStore } from '@/stores/dict'
import { useSiteStore } from '@/stores/site'
import { getToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'
import { resolveRouteTitle } from '@/utils/routeTitle'

const WHITE_LIST = new Set(['/login', '/404', '/403'])

function createPageLoadingGuard(router: Router): void {
  router.beforeEach(() => {
    feedback.progress.start()
  })

  router.afterEach(() => {
    setTimeout(() => {
      feedback.progress.done()
    }, 150)
  })

  router.onError(() => {
    feedback.progress.done()
  })
}

function createAuthGuard(router: Router): void {
  router.beforeEach((to) => {
    const siteStore = useSiteStore()
    if (!siteStore.loaded) {
      void siteStore.loadPublicSiteConfig().catch(() => undefined)
    }

    const token = getToken()
    if (!token) {
      if (WHITE_LIST.has(to.path)) {
        return true
      }
      return {
        path: '/login',
        query: { ...to.query, redirect: to.path },
      }
    }

    const dictStore = useDictStore()
    if (!dictStore.loaded) {
      void dictStore.loadAllDicts().catch(() => undefined)
    }

    if (to.path === '/login') {
      return { path: '/' }
    }
    return true
  })
}

function createPageTitleGuard(router: Router): void {
  const fallbackBaseTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'
  router.afterEach((to) => {
    if (typeof document === 'undefined') return
    const siteStore = useSiteStore()
    const baseTitle = siteStore.siteConfig.name || fallbackBaseTitle
    const pageTitle = resolveRouteTitle(to.meta, to.path)
    document.title = pageTitle ? `${pageTitle} | ${baseTitle}` : baseTitle
  })
}

export function setupRouterGuard(router: Router): void {
  createPageLoadingGuard(router)
  createAuthGuard(router)
  createPageTitleGuard(router)
}
