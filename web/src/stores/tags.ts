import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { router } from '@/router'
import { lStorage } from '@/utils/storage'

export interface TagItem {
  name: string
  path: string
  title?: string
  titleKey?: string
}

const WITHOUT_TAG_PATHS = new Set(['/404', '/403', '/login'])

export const useTagsStore = defineStore('tag', () => {
  const tags = ref<TagItem[]>(lStorage.get<TagItem[]>('tags') ?? [])
  const activeTag = ref<string>(lStorage.get<string>('activeTag') ?? '')

  const activeIndex = computed(() => tags.value.findIndex((item) => item.path === activeTag.value))

  function setActiveTag(path: string): void {
    activeTag.value = path
    lStorage.set('activeTag', path)
  }

  function setTags(nextTags: TagItem[]): void {
    tags.value = nextTags
    lStorage.set('tags', nextTags)
  }

  function addTag(tag: TagItem): void {
    setActiveTag(tag.path)
    if (WITHOUT_TAG_PATHS.has(tag.path) || tags.value.some((item) => item.path === tag.path)) {
      return
    }
    setTags([...tags.value, tag])
  }

  function removeTag(path: string): void {
    if (tags.value.length <= 1) return
    const idx = tags.value.findIndex((item) => item.path === path)
    if (idx === -1) return
    const nextTags = tags.value.filter((item) => item.path !== path)
    if (path === activeTag.value) {
      const target = nextTags[idx - 1] ?? nextTags[0]
      if (target) {
        void router.push(target.path)
      }
    }
    setTags(nextTags)
  }

  function removeOther(curPath: string = activeTag.value): void {
    const nextTags = tags.value.filter((tag) => tag.path === curPath)
    setTags(nextTags)
    if (curPath !== activeTag.value && nextTags.length > 0) {
      void router.push(nextTags[0]!.path)
    }
  }

  function removeLeft(curPath: string): void {
    const curIndex = tags.value.findIndex((item) => item.path === curPath)
    if (curIndex <= 0) return
    const filterTags = tags.value.filter((_, index) => index >= curIndex)
    setTags(filterTags)
    if (!filterTags.some((item) => item.path === activeTag.value) && filterTags.length > 0) {
      void router.push(filterTags[filterTags.length - 1]!.path)
    }
  }

  function removeRight(curPath: string): void {
    const curIndex = tags.value.findIndex((item) => item.path === curPath)
    if (curIndex === -1 || curIndex >= tags.value.length - 1) return
    const filterTags = tags.value.filter((_, index) => index <= curIndex)
    setTags(filterTags)
    if (!filterTags.some((item) => item.path === activeTag.value) && filterTags.length > 0) {
      void router.push(filterTags[filterTags.length - 1]!.path)
    }
  }

  function resetTags(): void {
    setTags([])
    setActiveTag('')
  }

  return {
    tags,
    activeTag,
    activeIndex,
    setActiveTag,
    setTags,
    addTag,
    removeTag,
    removeOther,
    removeLeft,
    removeRight,
    resetTags,
  }
})
