<template>
  <div class="flex h-full w-full overflow-hidden bg-canvas">
    <!-- 桌面端可折叠侧边栏 -->
    <div
      v-if="!isCompactScreen"
      class="h-full shrink-0 border-r border-default bg-surface transition-all duration-200"
      :class="appStore.collapsed ? 'w-16' : 'w-58'"
    >
      <SideBar :collapsed="appStore.collapsed" />
    </div>

    <!-- 窄屏/移动端抽屉侧边栏 -->
    <el-drawer
      v-else
      v-model="mobileDrawerOpen"
      direction="ltr"
      :with-header="false"
      size="232px"
      class="p-0!"
    >
      <SideBar :collapsed="false" @navigate="mobileDrawerOpen = false" />
    </el-drawer>

    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <AppHeader @toggle-sidebar="handleToggleSidebar" />
      <AppTags />
      <main class="app-scroll min-h-0 flex-1">
        <AppMain />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { breakpointsTailwind, useBreakpoints } from '@vueuse/core'
import { useAppStore } from '@/stores'
import AppHeader from './components/AppHeader.vue'
import AppMain from './components/AppMain.vue'
import AppTags from './components/AppTags.vue'
import SideBar from './components/SideBar.vue'

const appStore = useAppStore()
const breakpoints = useBreakpoints(breakpointsTailwind)
const isCompactScreen = breakpoints.smaller('lg')
const mobileDrawerOpen = ref(false)

watch(
  isCompactScreen,
  (compact) => {
    appStore.setFullScreen(!compact)
    if (compact) {
      mobileDrawerOpen.value = false
    }
  },
  { immediate: true },
)

function handleToggleSidebar(): void {
  if (isCompactScreen.value) {
    mobileDrawerOpen.value = !mobileDrawerOpen.value
  } else {
    appStore.switchCollapsed()
  }
}
</script>
