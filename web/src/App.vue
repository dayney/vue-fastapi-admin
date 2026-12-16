<template>
  <el-config-provider :locale="appStore.elLocale">
    <router-view />
  </el-config-provider>
</template>

<script setup lang="ts">
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import { resolveRouteTitle } from '@/i18n'
import { useAppStore } from '@/stores'

const appStore = useAppStore()
const route = useRoute()
const baseTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'

watch(
  () => appStore.locale,
  () => {
    if (typeof document === 'undefined') return
    const pageTitle = resolveRouteTitle(route.meta, route.path)
    document.title = pageTitle ? `${pageTitle} | ${baseTitle}` : baseTitle
  },
)
</script>
