import { computed, nextTick, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import { useDark } from '@vueuse/core'
import { getElementLocale, i18n, normalizeLocale, type SupportedLocale } from '@/i18n'
import { feedback } from '@/utils/feedback'
import { lStorage } from '@/utils/storage'

export const useAppStore = defineStore('app', () => {
  const reloadFlag = ref(true)
  const collapsed = ref(false)
  const fullScreen = ref(true)
  const globalSearchVisible = ref(false)
  const aliveKeys = ref<Record<string, number>>({})
  const isDark = useDark()
  const locale = ref<SupportedLocale>(normalizeLocale(lStorage.get<string>('locale')))

  const elLocale = computed(() => getElementLocale(locale.value))

  watch(
    locale,
    (val) => {
      i18n.global.locale.value = val
      if (typeof document !== 'undefined') {
        document.documentElement.lang = val
      }
    },
    { immediate: true },
  )

  async function reloadPage(): Promise<void> {
    feedback.progress.start()
    reloadFlag.value = false
    await nextTick()
    reloadFlag.value = true
    setTimeout(() => {
      if (typeof document !== 'undefined') {
        document.documentElement.scrollTo({ left: 0, top: 0 })
      }
      feedback.progress.done()
    }, 100)
  }

  function switchCollapsed(): void {
    collapsed.value = !collapsed.value
  }

  function setCollapsed(val: boolean): void {
    collapsed.value = val
  }

  function setFullScreen(val: boolean): void {
    fullScreen.value = val
  }

  function setGlobalSearchVisible(val: boolean): void {
    globalSearchVisible.value = val
  }

  function setAliveKeys(key: string, val: number): void {
    aliveKeys.value[key] = val
  }

  function setDark(val: boolean): void {
    isDark.value = val
  }

  function toggleDark(): void {
    isDark.value = !isDark.value
  }

  function setLocale(newLocale: SupportedLocale): void {
    const normalized = normalizeLocale(newLocale)
    locale.value = normalized
    lStorage.set('locale', normalized)
  }

  return {
    reloadFlag,
    collapsed,
    fullScreen,
    globalSearchVisible,
    aliveKeys,
    isDark,
    locale,
    elLocale,
    reloadPage,
    switchCollapsed,
    setCollapsed,
    setFullScreen,
    setGlobalSearchVisible,
    setAliveKeys,
    setDark,
    toggleDark,
    setLocale,
  }
})
