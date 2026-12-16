import type { Router } from 'vue-router'
import { resolveRouteTitle } from '@/i18n'
import { getToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'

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

    if (to.path === '/login') {
      return { path: '/' }
    }
    return true
  })
}

function createPageTitleGuard(router: Router): void {
  const baseTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'
  router.afterEach((to) => {
    if (typeof document === 'undefined') return
    const pageTitle = resolveRouteTitle(to.meta, to.path)
    document.title = pageTitle ? `${pageTitle} | ${baseTitle}` : baseTitle
  })
}

export function setupRouterGuard(router: Router): void {
  createPageLoadingGuard(router)
  createAuthGuard(router)
  createPageTitleGuard(router)
}
