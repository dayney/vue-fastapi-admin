<template>
  <header class="flex h-14 shrink-0 items-center justify-between border-b border-default bg-surface px-4">
    <div class="flex min-w-0 items-center gap-3">
      <el-tooltip
        :content="appStore.collapsed ? '展开侧边栏' : '收起侧边栏'"
        placement="bottom"
      >
        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
          @click="emit('toggleSidebar')"
        >
          <AppIcon
            :icon="appStore.collapsed ? 'mdi:format-indent-increase' : 'mdi:format-indent-decrease'"
            size="md"
          />
        </button>
      </el-tooltip>

      <el-breadcrumb separator="/" class="hidden md:flex">
        <el-breadcrumb-item v-for="(item, idx) in breadcrumbs" :key="item.path">
          <button
            v-if="idx < breadcrumbs.length - 1"
            type="button"
            class="inline-flex items-center gap-1.5 text-fg-secondary transition-colors hover:text-primary"
            @click="router.push(item.path)"
          >
            <AppIcon v-if="item.icon" :icon="item.icon" size="xs" />
            <span>{{ item.title }}</span>
          </button>
          <span v-else class="inline-flex items-center gap-1.5 font-medium text-fg">
            <AppIcon v-if="item.icon" :icon="item.icon" size="xs" />
            <span>{{ item.title }}</span>
          </span>
        </el-breadcrumb-item>
      </el-breadcrumb>
    </div>

    <div class="flex items-center gap-1.5">
      <!-- 全局菜单搜索触发按钮 -->
      <el-tooltip content="全局搜索 (Ctrl+K)" placement="bottom">
        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
          @click="appStore.setGlobalSearchVisible(true)"
        >
          <AppIcon icon="mdi:magnify" size="md" />
        </button>
      </el-tooltip>

      <MessageBell />

      <!-- 主题模式切换 -->
      <el-tooltip
        :content="appStore.isDark ? '浅色模式' : '暗黑模式'"
        placement="bottom"
      >
        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
          @click="appStore.toggleDark()"
        >
          <AppIcon
            :icon="appStore.isDark ? 'mdi:white-balance-sunny' : 'mdi:moon-waning-crescent'"
            size="md"
          />
        </button>
      </el-tooltip>

      <!-- 全屏切换 -->
      <el-tooltip
        v-if="appStore.fullScreen"
        :content="isFullscreen ? '退出全屏' : '全屏显示'"
        placement="bottom"
      >
        <button
          type="button"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
          @click="toggleFullscreen"
        >
          <AppIcon
            :icon="isFullscreen ? 'ant-design:fullscreen-exit-outlined' : 'ant-design:fullscreen-outlined'"
            size="md"
          />
        </button>
      </el-tooltip>

      <!-- GitHub 仓库 -->
      <el-tooltip content="GitHub 仓库" placement="bottom">
        <a
          href="https://github.com/mizhexiaoxiao/vue-fastapi-admin"
          target="_blank"
          rel="noopener noreferrer"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
        >
          <AppIcon icon="mdi:github" size="md" />
        </a>
      </el-tooltip>

      <!-- 用户头像下拉菜单 -->
      <el-dropdown trigger="click" @command="handleUserCommand">
        <button
          type="button"
          class="ml-1 flex items-center gap-2 rounded-lg px-2 py-1 text-fg transition-colors hover:bg-subtle"
        >
          <el-avatar :size="28" :src="userStore.avatar">
            {{ userStore.name.slice(0, 1).toUpperCase() }}
          </el-avatar>
          <span class="hidden max-w-28 truncate text-body font-medium sm:inline">
            {{ userStore.name }}
          </span>
          <AppIcon icon="mdi:chevron-down" size="xs" class="text-fg-muted" />
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="profile">
              <AppIcon icon="mdi:account-circle-outline" size="sm" class="mr-2" />
              个人中心
            </el-dropdown-item>
            <el-dropdown-item divided command="logout">
              <AppIcon icon="mdi:exit-to-app" size="sm" class="mr-2 text-danger" />
              <span class="text-danger">退出登录</span>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useFullscreen } from '@vueuse/core'
import { authApi } from '@/api/auth'
import AppIcon from '@/components/icon/AppIcon.vue'
import MessageBell from '@/components/notify/MessageBell.vue'
import { useAppStore, useUserStore } from '@/stores'
import { getRefreshToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'
import { resolveRouteTitle } from '@/utils/routeTitle'

const emit = defineEmits<{
  toggleSidebar: []
}>()

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const userStore = useUserStore()
const { isFullscreen, toggle: toggleFullscreen } = useFullscreen()

const breadcrumbs = computed(() =>
  route.matched
    .map((item) => ({
      path: item.path,
      icon: item.meta?.icon,
      title: resolveRouteTitle(item.meta, item.path),
    }))
    .filter((item) => Boolean(item.title)),
)

async function handleUserCommand(cmd: 'profile' | 'logout'): Promise<void> {
  if (cmd === 'profile') {
    await router.push('/profile')
    return
  }
  await feedback.confirm('确认退出当前登录账号吗？')
  await authApi.logout({ refresh_token: getRefreshToken() ?? undefined }).catch(() => undefined)
  await userStore.logout()
  feedback.message.success('已安全退出登录')
}
</script>
