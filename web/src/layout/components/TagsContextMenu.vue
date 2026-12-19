<template>
  <Teleport to="body">
    <div
      v-if="visible"
      ref="menuRef"
      class="fixed z-50 min-w-36 rounded-lg border border-default bg-elevated p-1 shadow-elevated"
      :style="{ left: `${x}px`, top: `${y}px` }"
    >
      <button
        v-for="item in menuOptions"
        :key="item.key"
        type="button"
        :disabled="item.disabled"
        class="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-caption transition-colors"
        :class="
          item.disabled
            ? 'cursor-not-allowed text-fg-muted opacity-50'
            : 'text-fg hover:bg-subtle hover:text-primary'
        "
        @click="handleAction(item.key)"
      >
        <AppIcon :icon="item.icon" size="xs" />
        <span>{{ item.labelKey }}</span>
      </button>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { onClickOutside } from '@vueuse/core'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useAppStore, useTagsStore } from '@/stores'

type ContextActionKey = 'reload' | 'close' | 'close-other' | 'close-left' | 'close-right'

const props = defineProps<{
  currentPath: string
  x: number
  y: number
}>()

const visible = defineModel<boolean>('visible', { default: false })
const menuRef = ref<HTMLElement | null>(null)
const route = useRoute()
const appStore = useAppStore()
const tagsStore = useTagsStore()

onClickOutside(menuRef, () => {
  visible.value = false
})

const menuOptions = computed<
  Array<{ key: ContextActionKey; labelKey: string; icon: string; disabled: boolean }>
>(() => {
  const tagsCount = tagsStore.tags.length
  const curIdx = tagsStore.tags.findIndex((item) => item.path === props.currentPath)
  const isCurrentActive = props.currentPath === tagsStore.activeTag

  return [
    {
      key: 'reload',
      labelKey: '重新加载',
      icon: 'mdi:refresh',
      disabled: !isCurrentActive,
    },
    {
      key: 'close',
      labelKey: '关闭当前',
      icon: 'mdi:close',
      disabled: tagsCount <= 1,
    },
    {
      key: 'close-other',
      labelKey: '关闭其他',
      icon: 'mdi:arrow-expand-horizontal',
      disabled: tagsCount <= 1,
    },
    {
      key: 'close-left',
      labelKey: '关闭左侧',
      icon: 'mdi:arrow-expand-left',
      disabled: tagsCount <= 1 || curIdx <= 0,
    },
    {
      key: 'close-right',
      labelKey: '关闭右侧',
      icon: 'mdi:arrow-expand-right',
      disabled: tagsCount <= 1 || curIdx === -1 || curIdx >= tagsCount - 1,
    },
  ]
})

function handleAction(key: ContextActionKey): void {
  visible.value = false
  switch (key) {
    case 'reload':
      if (route.meta.keepAlive && route.name) {
        appStore.setAliveKeys(String(route.name), Date.now())
      }
      void appStore.reloadPage()
      break
    case 'close':
      tagsStore.removeTag(props.currentPath)
      break
    case 'close-other':
      tagsStore.removeOther(props.currentPath)
      break
    case 'close-left':
      tagsStore.removeLeft(props.currentPath)
      break
    case 'close-right':
      tagsStore.removeRight(props.currentPath)
      break
  }
}
</script>
