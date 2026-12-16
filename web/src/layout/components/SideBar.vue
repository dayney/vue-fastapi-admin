<template>
  <aside class="flex h-full flex-col bg-surface text-fg select-none">
    <router-link
      to="/"
      class="flex h-14 shrink-0 items-center gap-2.5 border-b border-border-subtle px-4 transition-colors hover:bg-subtle"
      :class="collapsed ? 'justify-center px-0' : ''"
    >
      <AppIcon icon="custom:logo" size="xl" class="text-primary" />
      <span
        v-show="!collapsed"
        class="truncate text-subtitle font-bold tracking-tight text-fg"
      >
        {{ appTitle }}
      </span>
    </router-link>

    <el-scrollbar class="flex-1">
      <el-menu
        :default-active="activeMenuPath"
        :collapse="collapsed"
        :collapse-transition="false"
        unique-opened
        class="border-r-0! bg-transparent! py-2"
        @select="handleMenuSelect"
      >
        <SideMenuItem
          v-for="menu in sortedMenus"
          :key="menu.path"
          :item="menu"
        />
      </el-menu>
    </el-scrollbar>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useAppStore, usePermissionStore } from '@/stores'
import { isExternalUrl } from '@/utils/format'
import SideMenuItem from './SideMenuItem.vue'

withDefaults(
  defineProps<{
    collapsed?: boolean
  }>(),
  {
    collapsed: false,
  },
)

const emit = defineEmits<{
  navigate: []
}>()

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const permissionStore = usePermissionStore()
const appTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'

const sortedMenus = computed(() =>
  [...permissionStore.menus].sort((a, b) => (a.meta?.order ?? 0) - (b.meta?.order ?? 0)),
)

const activeMenuPath = computed(() => route.path)

function handleMenuSelect(index: string): void {
  if (isExternalUrl(index)) {
    window.open(index, '_blank', 'noopener,noreferrer')
    return
  }
  if (index === route.path) {
    void appStore.reloadPage()
  } else {
    void router.push(index)
  }
  emit('navigate')
}
</script>
