<template>
  <div class="flex min-h-screen w-full items-center justify-center bg-canvas px-6 py-12">
    <div
      class="flex w-full max-w-lg flex-col items-center rounded-2xl border border-default bg-surface p-8 text-center shadow-elevated"
    >
      <AppIcon icon="custom:service-unavailable" size="illustration" class="h-44 w-44" />

      <h1 class="mt-4 text-heading font-semibold text-fg">
        {{ title || t('components.maintenance.title') }}
      </h1>

      <p class="mt-2 text-body text-fg-secondary">
        {{ t('components.maintenance.subtitle') }}
      </p>

      <div class="mt-4 w-full rounded-xl border border-default bg-subtle px-4 py-3 text-body text-fg">
        {{ displayMessage }}
      </div>

      <p class="mt-3 text-caption text-fg-muted">
        {{ t('components.maintenance.adminTip') }}
      </p>

      <div class="mt-6 flex flex-wrap items-center justify-center gap-3">
        <el-button type="primary" @click="handleRefresh">
          <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
          {{ t('components.maintenance.refreshBtn') }}
        </el-button>
        <el-button v-if="showAdminLogin" @click="handleBackLogin">
          {{ t('components.maintenance.backLoginBtn') }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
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

const { t } = useI18n()
const router = useRouter()
const siteStore = useSiteStore()

const displayMessage = computed(
  () => props.message || siteStore.siteConfig.announcementBanner || t('components.maintenance.defaultMessage'),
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
