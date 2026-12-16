<template>
  <component
    :is="customSvgComponent"
    v-if="customSvgComponent"
    class="inline-block shrink-0"
    :class="sizeClass"
    aria-hidden="true"
  />
  <Icon
    v-else-if="icon"
    :icon="icon"
    class="inline-block shrink-0"
    :class="sizeClass"
    aria-hidden="true"
  />
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, type Component } from 'vue'
import { Icon } from '@iconify/vue'
import IconCustomLogo from '~icons/custom/logo'

export type IconSizeToken = 'xs' | 'sm' | 'md' | 'lg' | 'xl' | 'illustration'

const CUSTOM_ICONS: Record<string, Component> = {
  logo: IconCustomLogo,
  'front-page': defineAsyncComponent(() => import('~icons/custom/front-page')),
  forbidden: defineAsyncComponent(() => import('~icons/custom/forbidden')),
  'not-found': defineAsyncComponent(() => import('~icons/custom/not-found')),
  unauthorized: defineAsyncComponent(() => import('~icons/custom/unauthorized')),
  'server-error': defineAsyncComponent(() => import('~icons/custom/server-error')),
  'service-unavailable': defineAsyncComponent(() => import('~icons/custom/service-unavailable')),
  'no-data': defineAsyncComponent(() => import('~icons/custom/no-data')),
  'network-error': defineAsyncComponent(() => import('~icons/custom/network-error')),
}

const SIZE_CLASS_MAP: Record<Exclude<IconSizeToken, 'illustration'>, string> = {
  xs: 'app-icon--xs',
  sm: 'app-icon--sm',
  md: 'app-icon--md',
  lg: 'app-icon--lg',
  xl: 'app-icon--xl',
}

const props = withDefaults(
  defineProps<{
    icon?: string
    size?: IconSizeToken
  }>(),
  {
    icon: '',
    size: 'md',
  },
)

const customSvgComponent = computed<Component | null>(() => {
  if (!props.icon) return null
  if (props.icon.startsWith('custom:')) {
    const key = props.icon.slice('custom:'.length)
    return CUSTOM_ICONS[key] ?? null
  }
  return CUSTOM_ICONS[props.icon] ?? null
})

const sizeClass = computed(() => {
  if (props.size === 'illustration') {
    return ''
  }
  return SIZE_CLASS_MAP[props.size]
})
</script>

<style scoped>
.app-icon--xs {
  width: var(--app-icon-size-xs);
  height: var(--app-icon-size-xs);
  font-size: var(--app-icon-size-xs);
}
.app-icon--sm {
  width: var(--app-icon-size-sm);
  height: var(--app-icon-size-sm);
  font-size: var(--app-icon-size-sm);
}
.app-icon--md {
  width: var(--app-icon-size-md);
  height: var(--app-icon-size-md);
  font-size: var(--app-icon-size-md);
}
.app-icon--lg {
  width: var(--app-icon-size-lg);
  height: var(--app-icon-size-lg);
  font-size: var(--app-icon-size-lg);
}
.app-icon--xl {
  width: var(--app-icon-size-xl);
  height: var(--app-icon-size-xl);
  font-size: var(--app-icon-size-xl);
}
</style>
