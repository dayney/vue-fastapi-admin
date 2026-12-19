<template>
  <div class="flex h-full flex-col gap-4 p-5">
    <header
      v-if="showHeader"
      class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-default bg-surface px-5 py-3.5 shadow-card"
    >
      <slot name="header">
        <div class="flex items-center gap-3">
          <h1 class="text-title font-semibold text-fg">{{ resolvedTitle }}</h1>
          <slot name="subtitle" />
        </div>
        <div class="flex items-center gap-2">
          <slot name="action" />
        </div>
      </slot>
    </header>

    <main class="min-h-0 flex-1">
      <slot />
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { resolveRouteTitle } from '@/utils/routeTitle'
const props = withDefaults(
  defineProps<{
    title?: string
    showHeader?: boolean
  }>(),
  {
    title: '',
    showHeader: true,
  },
)

const route = useRoute()
const resolvedTitle = computed(
  () => props.title || resolveRouteTitle(route.meta, route.path),
)
</script>
