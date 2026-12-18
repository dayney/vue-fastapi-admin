<template>
  <el-tag
    v-if="matchedItem"
    :type="resolvedType"
    :size="size"
    :effect="effect"
    :class="matchedItem.css_class || undefined"
  >
    {{ matchedItem.displayLabel }}
  </el-tag>
  <span v-else class="text-fg-secondary">{{ displayFallback }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useDict } from '@/composables/useDict'
import type { DictColorType } from '@/types/common'

const VALID_TAG_TYPES = new Set<DictColorType>(['primary', 'success', 'warning', 'danger', 'info'])

const props = withDefaults(
  defineProps<{
    dictType: string
    value: string | number | boolean | null | undefined
    fallbackText?: string
    size?: 'large' | 'default' | 'small'
    effect?: 'dark' | 'light' | 'plain'
  }>(),
  {
    fallbackText: '-',
    size: 'small',
    effect: 'light',
  },
)

const { getItem } = useDict(props.dictType)

const matchedItem = computed(() => getItem(props.dictType, props.value))

const resolvedType = computed<DictColorType>(() => {
  const color = matchedItem.value?.color_type as DictColorType | undefined
  if (color && VALID_TAG_TYPES.has(color)) {
    return color
  }
  return 'info'
})

const displayFallback = computed(() => {
  if (props.value === null || props.value === undefined || props.value === '') {
    return props.fallbackText
  }
  return String(props.value)
})
</script>
