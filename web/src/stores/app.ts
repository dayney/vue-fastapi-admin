import { nextTick, ref } from 'vue'
import { defineStore } from 'pinia'
import { useDark } from '@vueuse/core'
import { feedback } from '@/utils/feedback'

export const useAppStore = defineStore('app', () => {
  const reloadFlag = ref(true)
  const collapsed = ref(false)
  const fullScreen = ref(true)
  const globalSearchVisible = ref(false)
  const aliveKeys = ref<Record<string, number>>({})
  const isDark = useDark()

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

  return {
    reloadFlag,
    collapsed,
    fullScreen,
    globalSearchVisible,
    aliveKeys,
    isDark,
    reloadPage,
    switchCollapsed,
    setCollapsed,
    setFullScreen,
    setGlobalSearchVisible,
    setAliveKeys,
    setDark,
    toggleDark,
  }
})
