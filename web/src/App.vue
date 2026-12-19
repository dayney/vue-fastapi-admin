<template>
  <el-config-provider :locale="zhCn">
    <MaintenanceView v-if="showMaintenance" />
    <router-view v-else />
    <WatermarkOverlay />
  </el-config-provider>
</template>

<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import MaintenanceView from '@/components/common/MaintenanceView.vue'
import WatermarkOverlay from '@/components/common/WatermarkOverlay.vue'
import { useUserStore } from '@/stores'
import { useSiteStore } from '@/stores/site'
import { resolveRouteTitle } from '@/utils/routeTitle'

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
  () => siteStore.siteConfig.name,
  () => {
    updateDocumentTitle()
  },
)

onMounted(() => {
  void siteStore.loadPublicSiteConfig().catch(() => undefined)
})
</script>
