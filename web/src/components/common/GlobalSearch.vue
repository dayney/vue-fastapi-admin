<template>
  <el-dialog
    v-model="visible"
    :show-close="false"
    width="560px"
    align-center
    destroy-on-close
    @opened="focusInput"
  >
    <template #header>
      <div class="flex items-center gap-2 border-b border-default pb-3">
        <AppIcon icon="mdi:magnify" size="md" class="text-fg-muted" />
        <el-input
          ref="inputRef"
          v-model="keyword"
          clearable
          :placeholder="t('components.globalSearch.placeholder')"
          @keydown.down.prevent="moveSelection(1)"
          @keydown.up.prevent="moveSelection(-1)"
          @keydown.enter.prevent="confirmSelection"
        />
      </div>
    </template>

    <div v-if="filteredItems.length === 0" class="py-8">
      <el-empty :description="t('components.globalSearch.empty')" :image-size="64" />
    </div>

    <ul v-else class="app-scroll max-h-80 space-y-1">
      <li v-for="(item, idx) in filteredItems" :key="item.fullPath">
        <button
          type="button"
          class="flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left transition-colors"
          :class="
            idx === activeIndex
              ? 'bg-primary-soft text-primary'
              : 'text-fg hover:bg-subtle'
          "
          @mouseenter="activeIndex = idx"
          @click="navigateTo(item)"
        >
          <div class="flex min-w-0 items-center gap-2.5">
            <AppIcon v-if="item.icon" :icon="item.icon" size="md" class="shrink-0" />
            <div class="min-w-0">
              <div class="truncate text-body font-medium">{{ item.title }}</div>
              <div class="truncate text-caption text-fg-muted">{{ item.breadcrumb }}</div>
            </div>
          </div>
          <span class="ml-3 shrink-0 text-caption text-fg-muted">{{ item.fullPath }}</span>
        </button>
      </li>
    </ul>

    <template #footer>
      <div class="flex items-center justify-between text-caption text-fg-muted">
        <div class="flex items-center gap-4">
          <span>{{ t('components.globalSearch.navigateTip') }}</span>
          <span>{{ t('components.globalSearch.selectTip') }}</span>
          <span>{{ t('components.globalSearch.closeTip') }}</span>
        </div>
        <span class="rounded border border-default bg-subtle px-1.5 py-0.5">
          {{ t('components.globalSearch.shortcutHint') }}
        </span>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { InputInstance } from 'element-plus'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import { resolveRouteTitle } from '@/i18n'
import { usePermissionStore } from '@/stores/permission'
import type { AppRouteRecord } from '@/types/router'
import { isExternalUrl } from '@/utils/format'

interface SearchMenuItem {
  title: string
  breadcrumb: string
  fullPath: string
  icon: string
}

const visible = defineModel<boolean>('visible', { default: false })

const { t } = useI18n()
const router = useRouter()
const permissionStore = usePermissionStore()

const inputRef = ref<InputInstance | null>(null)
const keyword = ref('')
const activeIndex = ref(0)

function joinRoutePath(base: string, seg: string): string {
  if (isExternalUrl(seg)) return seg
  if (!seg) return base || '/'
  if (seg.startsWith('/')) return seg
  const normalizedBase = base.endsWith('/') ? base.slice(0, -1) : base
  return `${normalizedBase}/${seg}`
}

function collectLeafMenus(
  routes: AppRouteRecord[],
  basePath = '',
  parentTitles: string[] = [],
): SearchMenuItem[] {
  const result: SearchMenuItem[] = []
  for (const route of routes) {
    if (route.isHidden || route.meta?.isHidden) continue
    const fullPath = joinRoutePath(basePath, route.path)
    const title = resolveRouteTitle(route.meta, fullPath) || String(route.name ?? '')
    const visibleChildren = (route.children ?? []).filter((c) => !c.isHidden && !c.meta?.isHidden)

    if (visibleChildren.length > 0) {
      result.push(...collectLeafMenus(visibleChildren, fullPath, [...parentTitles, title]))
    } else if (route.name) {
      const leafPath =
        route.children?.length === 1 && route.children[0]
          ? joinRoutePath(fullPath, route.children[0].path)
          : fullPath
      const resolvedTitle = resolveRouteTitle(route.meta, leafPath) || title
      result.push({
        title: resolvedTitle,
        breadcrumb: [...parentTitles, resolvedTitle].join(' / '),
        fullPath: leafPath,
        icon: route.meta?.icon ?? '',
      })
    }
  }
  return result
}

const searchableMenus = computed<SearchMenuItem[]>(() => collectLeafMenus(permissionStore.menus))

const filteredItems = computed<SearchMenuItem[]>(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return searchableMenus.value
  return searchableMenus.value.filter(
    (item) =>
      item.title.toLowerCase().includes(q) ||
      item.fullPath.toLowerCase().includes(q) ||
      item.breadcrumb.toLowerCase().includes(q),
  )
})

watch(filteredItems, () => {
  activeIndex.value = 0
})

watch(visible, (open) => {
  if (open) {
    keyword.value = ''
    activeIndex.value = 0
  }
})

function focusInput(): void {
  void nextTick(() => {
    inputRef.value?.focus()
  })
}

function moveSelection(delta: number): void {
  const len = filteredItems.value.length
  if (len === 0) return
  activeIndex.value = (activeIndex.value + delta + len) % len
}

function navigateTo(item: SearchMenuItem): void {
  visible.value = false
  if (isExternalUrl(item.fullPath)) {
    window.open(item.fullPath, '_blank', 'noopener,noreferrer')
    return
  }
  void router.push(item.fullPath)
}

function confirmSelection(): void {
  const selected = filteredItems.value[activeIndex.value]
  if (selected) {
    navigateTo(selected)
  }
}

function handleKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    visible.value = !visible.value
  }
}

onMounted(() => {
  if (typeof window !== 'undefined') {
    window.addEventListener('keydown', handleKeydown)
  }
})

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', handleKeydown)
  }
})
</script>
