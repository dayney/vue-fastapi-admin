import { ref } from 'vue'
import { defineStore } from 'pinia'
import { http } from '@/api/request'
import { normalizeLocale } from '@/i18n'
import { useAppStore } from '@/stores/app'
import type { ApiResponse } from '@/types/api'
import type { PublicSiteConfigRaw, SiteConfigState } from '@/types/common'
import { lStorage } from '@/utils/storage'

function toBoolean(value: unknown): boolean {
  if (typeof value === 'boolean') return value
  if (typeof value === 'string') return value.trim().toLowerCase() === 'true'
  return Boolean(value)
}

function toStringVal(value: unknown, fallback = ''): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number') return String(value)
  return fallback
}

function createDefaultSiteConfig(): SiteConfigState {
  return {
    name: import.meta.env.VITE_TITLE || 'Vue FastAPI Admin',
    shortName: 'VFA',
    slogan: '',
    description: '',
    copyright: '',
    logo: '',
    logoDark: '',
    favicon: '',
    loginBg: '',
    icpNumber: '',
    policeNumber: '',
    userAgreement: '',
    privacyPolicy: '',
    loginWelcome: '',
    supportContact: '',
    watermarkTemplate: '',
    defaultLocale: 'zh-CN',
    defaultDark: false,
    watermarkEnabled: false,
    maintenanceMode: false,
    announcementBanner: '',
    captchaEnabled: false,
  }
}

function applyDocumentBranding(config: SiteConfigState): void {
  if (typeof document === 'undefined') return

  if (config.name) {
    document.title = config.name
  }

  if (config.favicon) {
    let link = document.querySelector<HTMLLinkElement>('link[rel~="icon"]')
    if (!link) {
      link = document.createElement('link')
      link.rel = 'icon'
      document.head.appendChild(link)
    }
    link.href = config.favicon
  }
}

function applySiteDefaults(config: SiteConfigState): void {
  const appStore = useAppStore()
  if (lStorage.get<string>('locale') === null && config.defaultLocale) {
    appStore.locale = normalizeLocale(config.defaultLocale)
  }
  if (typeof window !== 'undefined' && !window.localStorage.getItem('vueuse-color-scheme')) {
    appStore.setDark(config.defaultDark)
  }
}

export const useSiteStore = defineStore('site', () => {
  const siteConfig = ref<SiteConfigState>(createDefaultSiteConfig())
  const loaded = ref(false)
  let pendingRequest: Promise<SiteConfigState> | null = null

  async function loadPublicSiteConfig(force = false): Promise<SiteConfigState> {
    if (loaded.value && !force) {
      return siteConfig.value
    }
    if (pendingRequest) {
      return pendingRequest
    }
    pendingRequest = http
      .get<ApiResponse<PublicSiteConfigRaw>>('/site/public', { noNeedToken: true })
      .then((res) => {
        const raw = res.data
        const fallback = createDefaultSiteConfig()
        const nextConfig: SiteConfigState = {
          name: toStringVal(raw['site.name'], fallback.name),
          shortName: toStringVal(raw['site.short_name'], fallback.shortName),
          slogan: toStringVal(raw['site.slogan']),
          description: toStringVal(raw['site.description']),
          copyright: toStringVal(raw['site.copyright']),
          logo: toStringVal(raw['site.logo']),
          logoDark: toStringVal(raw['site.logo_dark']),
          favicon: toStringVal(raw['site.favicon']),
          loginBg: toStringVal(raw['site.login_bg']),
          icpNumber: toStringVal(raw['site.icp_number']),
          policeNumber: toStringVal(raw['site.police_number']),
          userAgreement: toStringVal(raw['site.user_agreement']),
          privacyPolicy: toStringVal(raw['site.privacy_policy']),
          loginWelcome: toStringVal(raw['site.login_welcome']),
          supportContact: toStringVal(raw['site.support_contact']),
          watermarkTemplate: toStringVal(raw['site.watermark_template']),
          defaultLocale: toStringVal(raw['site.default_locale'], 'zh-CN'),
          defaultDark: toBoolean(raw['site.default_dark']),
          watermarkEnabled: toBoolean(raw['site.watermark_enabled']),
          maintenanceMode: toBoolean(raw['site.maintenance_mode']),
          announcementBanner: toStringVal(raw['site.announcement_banner']),
          captchaEnabled: toBoolean(raw['security.captcha_enabled']),
        }
        siteConfig.value = nextConfig
        const isFirstLoad = !loaded.value
        loaded.value = true
        applyDocumentBranding(nextConfig)
        if (isFirstLoad) {
          applySiteDefaults(nextConfig)
        }
        return nextConfig
      })
      .finally(() => {
        pendingRequest = null
      })

    return pendingRequest
  }

  return {
    siteConfig,
    loaded,
    loadPublicSiteConfig,
  }
})
