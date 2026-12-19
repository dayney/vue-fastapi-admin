<template>
  <div class="flex min-h-screen w-full items-center justify-center bg-canvas px-6 py-12">
    <div
      class="flex w-full max-w-lg flex-col items-center rounded-2xl border border-default bg-surface p-8 text-center shadow-elevated"
    >
      <AppIcon icon="custom:service-unavailable" size="illustration" class="h-44 w-44" />

      <h1 class="mt-4 text-heading font-semibold text-fg">
        {{ title || '系统维护中' }}
      </h1>

      <p class="mt-2 text-body text-fg-secondary">
        当前系统正在进行例行升级或维护，普通账号暂时无法访问
      </p>

      <div class="mt-4 w-full rounded-xl border border-default bg-subtle px-4 py-3 text-body text-fg">
        {{ displayMessage }}
      </div>

      <p class="mt-3 text-caption text-fg-muted">
        超级管理员仍可正常登录并关闭维护模式
      </p>

      <div class="mt-6 flex flex-wrap items-center justify-center gap-3">
        <el-button type="primary" @click="handleRefresh">
          <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
          刷新页面
        </el-button>
        <el-button v-if="showAdminLogin" @click="handleBackLogin">
          返回登录页
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useSiteStore } from '@/stores/site'

const props = withDefaults(
  defineProps<{
    title?: string
    message?: string
    showAdminLogin?: boolean
  }>(),
  {
    title: '',
    message: '',
    showAdminLogin: true,
  },
)

const emit = defineEmits<{
  refresh: []
  login: []
}>()

const router = useRouter()
const siteStore = useSiteStore()

const displayMessage = computed(
  () => props.message || siteStore.siteConfig.announcementBanner || '我们正在优化服务体验，请稍后刷新页面重试。如有紧急需要请联系系统管理员。',
)

function handleRefresh(): void {
  emit('refresh')
  if (typeof window !== 'undefined') {
    window.location.reload()
  }
}

function handleBackLogin(): void {
  emit('login')
  void router.push('/login')
}
</script>
