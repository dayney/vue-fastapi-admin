<template>
  <el-config-provider :locale="appStore.elLocale">
    <MaintenanceView v-if="showMaintenance" />
    <router-view v-else />
    <WatermarkOverlay />
  </el-config-provider>
</template>

<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import MaintenanceView from '@/components/common/MaintenanceView.vue'
import WatermarkOverlay from '@/components/common/WatermarkOverlay.vue'
import { resolveRouteTitle } from '@/i18n'
import { useAppStore, useUserStore } from '@/stores'
import { useSiteStore } from '@/stores/site'

const appStore = useAppStore()
const siteStore = useSiteStore()
const userStore = useUserStore()
const route = useRoute()
const fallbackBaseTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'

const showMaintenance = computed(
  () =>
    siteStore.siteConfig.maintenanceMode &&
    !userStore.isSuperUser &&
    route.path !== '/login',
)

function updateDocumentTitle(): void {
  if (typeof document === 'undefined') return
  const baseTitle = siteStore.siteConfig.name || fallbackBaseTitle
  const pageTitle = resolveRouteTitle(route.meta, route.path)
  document.title = pageTitle ? `${pageTitle} | ${baseTitle}` : baseTitle
}

watch(
  [() => appStore.locale, () => siteStore.siteConfig.name],
  () => {
    updateDocumentTitle()
  },
)

onMounted(() => {
  void siteStore.loadPublicSiteConfig().catch(() => undefined)
})
</script>
