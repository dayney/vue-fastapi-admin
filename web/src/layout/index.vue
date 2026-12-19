<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-canvas">
    <!-- 顶部全站公告横幅 -->
    <div
      v-if="showAnnouncement"
      class="flex shrink-0 items-center justify-between gap-3 border-b border-default bg-primary-soft px-4 py-2 text-caption text-primary"
    >
      <div class="flex min-w-0 items-center gap-2">
        <AppIcon icon="carbon:bullhorn" size="sm" class="shrink-0" />
        <span class="shrink-0 font-semibold">{{ t('layout.announcementPrefix') }}:</span>
        <span class="truncate text-fg">{{ siteStore.siteConfig.announcementBanner }}</span>
      </div>
      <button
        type="button"
        class="flex h-5 w-5 shrink-0 items-center justify-center rounded text-fg-muted transition-colors hover:bg-subtle hover:text-fg"
        @click="bannerDismissed = true"
      >
        <AppIcon icon="mdi:close" size="xs" />
      </button>
    </div>

    <div class="flex min-h-0 flex-1 overflow-hidden">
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
        <footer
          v-if="footerItems.length > 0"
          class="flex shrink-0 flex-wrap items-center justify-center gap-x-4 gap-y-1 border-t border-border-subtle bg-surface px-4 py-2 text-caption text-fg-muted"
        >
          <span v-for="(item, idx) in footerItems" :key="idx">{{ item }}</span>
        </footer>
      </div>
    </div>

    <!-- 全局菜单搜索弹层 (Ctrl+K / Cmd+K) -->
    <GlobalSearch v-model:visible="appStore.globalSearchVisible" />

    <!-- 全局单实例三态 AI 助手工作台 -->
    <AgentWorkspaceShell />

    <!-- 重要未读公告弹窗 -->
    <el-dialog
      v-model="noticeDialogVisible"
      :title="t('layout.unreadNoticeTitle')"
      width="540px"
      align-center
    >
      <div v-if="unreadNotice" class="space-y-3">
        <div class="flex flex-wrap items-center gap-2">
          <el-tag v-if="unreadNotice.is_top" type="danger" size="small" effect="light">
            {{ t('layout.unreadNoticeTopTag') }}
          </el-tag>
          <el-tag :type="unreadNotice.type === 2 ? 'warning' : 'primary'" size="small" effect="light">
            {{
              unreadNotice.type === 2
                ? t('layout.unreadNoticeTypeAnnouncement')
                : t('layout.unreadNoticeTypeNotice')
            }}
          </el-tag>
          <span class="text-subtitle font-semibold text-fg">{{ unreadNotice.title }}</span>
        </div>

        <p v-if="unreadNotice.publish_time" class="text-caption text-fg-muted">
          {{ formatDateTime(unreadNotice.publish_time) }}
        </p>

        <div class="app-scroll max-h-72 rounded-xl border border-default bg-subtle p-4 text-body leading-relaxed whitespace-pre-wrap text-fg">
          {{ noticePlainContent }}
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <el-button @click="noticeDialogVisible = false">
            {{ t('layout.closeNoticeLater') }}
          </el-button>
          <el-button type="primary" :loading="markingNoticeRead" @click="handleMarkNoticeRead">
            {{ t('layout.markNoticeRead') }}
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { breakpointsTailwind, useBreakpoints } from '@vueuse/core'
import { useI18n } from 'vue-i18n'
import { authApi, type LatestUnreadNotice } from '@/api/auth'
import AgentWorkspaceShell from '@/components/agent/AgentWorkspaceShell.vue'
import GlobalSearch from '@/components/common/GlobalSearch.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useVersionCheck } from '@/composables/useVersionCheck'
import { useAppStore } from '@/stores'
import { useSiteStore } from '@/stores/site'
import { formatDateTime } from '@/utils/format'
import AppHeader from './components/AppHeader.vue'
import AppMain from './components/AppMain.vue'
import AppTags from './components/AppTags.vue'
import SideBar from './components/SideBar.vue'

const { t } = useI18n()
const appStore = useAppStore()
const siteStore = useSiteStore()
useVersionCheck()
const breakpoints = useBreakpoints(breakpointsTailwind)
const isCompactScreen = breakpoints.smaller('lg')
const mobileDrawerOpen = ref(false)
const bannerDismissed = ref(false)

const unreadNotice = ref<LatestUnreadNotice | null>(null)
const noticeDialogVisible = ref(false)
const markingNoticeRead = ref(false)

const showAnnouncement = computed(
  () => Boolean(siteStore.siteConfig.announcementBanner) && !bannerDismissed.value,
)

const footerItems = computed(() =>
  [
    siteStore.siteConfig.copyright,
    siteStore.siteConfig.icpNumber,
    siteStore.siteConfig.policeNumber,
    siteStore.siteConfig.supportContact,
  ].filter(Boolean),
)

const noticePlainContent = computed(() => {
  const raw = unreadNotice.value?.content ?? ''
  return raw
    .replace(/<\s*br\s*\/?>/gi, '\n')
    .replace(/<\/\s*(?:p|div|li|h[1-6])\s*>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
})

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

watch(
  () => siteStore.siteConfig.announcementBanner,
  () => {
    bannerDismissed.value = false
  },
)

function handleToggleSidebar(): void {
  if (isCompactScreen.value) {
    mobileDrawerOpen.value = !mobileDrawerOpen.value
  } else {
    appStore.switchCollapsed()
  }
}

async function checkLatestUnreadNotice(): Promise<void> {
  try {
    const res = await authApi.getLatestUnreadNotice()
    if (res.data) {
      unreadNotice.value = res.data
      noticeDialogVisible.value = true
    }
  } catch {
    // 公告检查失败不影响主布局加载
  }
}

async function handleMarkNoticeRead(): Promise<void> {
  if (!unreadNotice.value) return
  markingNoticeRead.value = true
  try {
    await authApi.markNotifyRead(unreadNotice.value.notify_message_id)
    noticeDialogVisible.value = false
    unreadNotice.value = null
  } finally {
    markingNoticeRead.value = false
  }
}

onMounted(() => {
  void checkLatestUnreadNotice()
})
</script>
