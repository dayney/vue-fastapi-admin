<template>
  <el-sub-menu v-if="displayChildren.length > 0" :index="fullPath">
    <template #title>
      <AppIcon v-if="nodeIcon" :icon="nodeIcon" size="md" class="mr-2.5 shrink-0" />
      <span class="truncate">{{ nodeTitle }}</span>
    </template>
    <SideMenuItem
      v-for="child in displayChildren"
      :key="child.path"
      :item="child"
      :base-path="fullPath"
    />
  </el-sub-menu>

  <el-menu-item v-else :index="fullPath">
    <AppIcon v-if="nodeIcon" :icon="nodeIcon" size="md" class="mr-2.5 shrink-0" />
    <template #title>
      <span class="truncate">{{ nodeTitle }}</span>
    </template>
  </el-menu-item>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { resolveRouteTitle } from '@/utils/routeTitle'
import type { AppRouteRecord } from '@/types/router'
import { isExternalUrl } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    item: AppRouteRecord
    basePath?: string
  }>(),
  {
    basePath: '',
  },
)

function joinPath(base: string, seg: string): string {
  if (isExternalUrl(seg)) return seg
  if (!seg) return base || '/'
  if (seg.startsWith('/')) return seg
  const normalizedBase = base.endsWith('/') ? base.slice(0, -1) : base
  return `${normalizedBase}/${seg}`
}

const visibleChildren = computed(() =>
  (props.item.children ?? [])
    .filter((child) => !child.isHidden && !child.meta?.isHidden)
    .sort((a, b) => (a.meta?.order ?? 0) - (b.meta?.order ?? 0)),
)

const singleChild = computed<AppRouteRecord | null>(() => {
  if (visibleChildren.value.length === 1 && !visibleChildren.value[0]?.children?.length) {
    return visibleChildren.value[0] ?? null
  }
  return null
})

// 若目录仅包含一个叶子子路由（如 /workbench 或顶级直挂菜单），自动拍平提升为单级菜单
const effectiveNode = computed<AppRouteRecord>(() => singleChild.value ?? props.item)

const displayChildren = computed<AppRouteRecord[]>(() =>
  singleChild.value ? [] : visibleChildren.value,
)

const fullPath = computed(() => {
  const parentFull = joinPath(props.basePath, props.item.path)
  if (singleChild.value) {
    return joinPath(parentFull, singleChild.value.path)
  }
  return parentFull
})

const nodeIcon = computed(() => effectiveNode.value.meta?.icon ?? props.item.meta?.icon ?? '')

const nodeTitle = computed(() =>
  resolveRouteTitle(effectiveNode.value.meta, fullPath.value) ||
  resolveRouteTitle(props.item.meta, fullPath.value) ||
  String(effectiveNode.value.name ?? ''),
)
</script>
