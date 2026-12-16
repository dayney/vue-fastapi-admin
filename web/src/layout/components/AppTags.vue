<template>
  <div class="hidden h-10 shrink-0 items-center border-b border-default bg-surface px-2 sm:flex">
    <button
      type="button"
      class="flex h-7 w-7 shrink-0 items-center justify-center rounded text-fg-muted transition-colors hover:bg-subtle hover:text-fg"
      @click="scrollByOffset(-160)"
    >
      <AppIcon icon="mdi:chevron-left" size="sm" />
    </button>

    <div
      ref="scrollContainerRef"
      class="app-scroll flex flex-1 items-center gap-1.5 overflow-x-auto px-1"
      @wheel.prevent="handleWheel"
    >
      <div
        v-for="tag in tagsStore.tags"
        :key="tag.path"
        :ref="(el) => setTagEl(tag.path, el as HTMLElement | null)"
        class="group flex h-7 shrink-0 cursor-pointer items-center gap-1.5 rounded-md border px-2.5 text-caption transition-colors"
        :class="
          tagsStore.activeTag === tag.path
            ? 'border-primary bg-primary-soft font-medium text-primary'
            : 'border-border-subtle bg-canvas text-fg-secondary hover:border-default hover:text-fg'
        "
        @click="handleTagClick(tag.path)"
        @contextmenu.prevent="handleContextMenu($event, tag.path)"
      >
        <span class="max-w-36 truncate">{{ resolveTagTitle(tag) }}</span>
        <button
          v-if="tagsStore.tags.length > 1"
          type="button"
          class="flex h-4 w-4 items-center justify-center rounded-full text-fg-muted transition-colors hover:bg-subtle hover:text-fg"
          @click.stop="tagsStore.removeTag(tag.path)"
        >
          <AppIcon icon="mdi:close" size="xs" />
        </button>
      </div>
    </div>

    <button
      type="button"
      class="flex h-7 w-7 shrink-0 items-center justify-center rounded text-fg-muted transition-colors hover:bg-subtle hover:text-fg"
      @click="scrollByOffset(160)"
    >
      <AppIcon icon="mdi:chevron-right" size="sm" />
    </button>

    <TagsContextMenu
      v-model:visible="contextMenu.visible"
      :current-path="contextMenu.currentPath"
      :x="contextMenu.x"
      :y="contextMenu.y"
    />
  </div>
</template>

<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/icon/AppIcon.vue'
import { resolveRouteTitle } from '@/i18n'
import { type TagItem, useTagsStore } from '@/stores'
import TagsContextMenu from './TagsContextMenu.vue'

const route = useRoute()
const router = useRouter()
const tagsStore = useTagsStore()
const scrollContainerRef = ref<HTMLElement | null>(null)
const tagElementMap = new Map<string, HTMLElement>()

const contextMenu = reactive({
  visible: false,
  currentPath: '',
  x: 0,
  y: 0,
})

function setTagEl(path: string, el: HTMLElement | null): void {
  if (el) {
    tagElementMap.set(path, el)
  } else {
    tagElementMap.delete(path)
  }
}

function resolveTagTitle(tag: TagItem): string {
  return resolveRouteTitle({ titleKey: tag.titleKey, title: tag.title }, tag.path) || tag.name || tag.path
}

function scrollByOffset(delta: number): void {
  scrollContainerRef.value?.scrollBy({ left: delta, behavior: 'smooth' })
}

function handleWheel(event: WheelEvent): void {
  const delta = Math.abs(event.deltaY) >= Math.abs(event.deltaX) ? event.deltaY : event.deltaX
  scrollContainerRef.value?.scrollBy({ left: delta })
}

function handleTagClick(path: string): void {
  if (path !== route.fullPath) {
    void router.push(path)
  }
}

function handleContextMenu(event: MouseEvent, path: string): void {
  contextMenu.currentPath = path
  contextMenu.x = event.clientX
  contextMenu.y = event.clientY
  contextMenu.visible = true
}

watch(
  () => route.fullPath,
  () => {
    tagsStore.addTag({
      name: String(route.name ?? ''),
      path: route.fullPath,
      title: route.meta.title,
      titleKey: route.meta.titleKey,
    })
  },
  { immediate: true },
)

watch(
  () => tagsStore.activeTag,
  async (activePath) => {
    await nextTick()
    const el = tagElementMap.get(activePath)
    el?.scrollIntoView({ behavior: 'smooth', inline: 'nearest', block: 'nearest' })
  },
)
</script>
