<template>
  <router-view v-slot="{ Component, route }">
    <Transition name="fade-slide" mode="out-in">
      <KeepAlive :include="keepAliveNames">
        <component
          :is="Component"
          v-if="appStore.reloadFlag"
          :key="resolveViewKey(route)"
        />
      </KeepAlive>
    </Transition>
  </router-view>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter, type RouteLocationNormalizedLoaded } from 'vue-router'
import { useAppStore } from '@/stores'

const appStore = useAppStore()
const router = useRouter()

const keepAliveNames = computed(() =>
  router
    .getRoutes()
    .filter((item) => item.meta?.keepAlive && item.name)
    .map((item) => String(item.name)),
)

function resolveViewKey(route: RouteLocationNormalizedLoaded): string {
  const routeName = route.name ? String(route.name) : ''
  const version = routeName ? appStore.aliveKeys[routeName] : undefined
  return version ? `${route.fullPath}-${version}` : route.fullPath
}
</script>
