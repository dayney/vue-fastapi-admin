<template>
  <el-popover
    v-model:visible="popoverVisible"
    placement="bottom-start"
    :width="360"
    trigger="click"
  >
    <template #reference>
      <el-input
        v-model="modelValue"
        clearable
        :placeholder="placeholder ?? '选择或输入 Iconify 图标名称'"
      >
        <template #prepend>
          <div class="flex items-center justify-center text-fg-secondary">
            <AppIcon :icon="modelValue || 'mdi:apps'" size="md" />
          </div>
        </template>
      </el-input>
    </template>

    <div class="space-y-3">
      <el-input
        v-model="keyword"
        clearable
        placeholder="搜索图标名称，例如 user、home、cog..."
      >
        <template #prefix>
          <AppIcon icon="mdi:magnify" size="sm" />
        </template>
      </el-input>

      <div class="app-scroll grid max-h-56 grid-cols-7 gap-1.5 pr-1">
        <button
          v-for="item in filteredIcons"
          :key="item"
          type="button"
          class="flex h-9 w-full items-center justify-center rounded-md border transition-colors"
          :class="
            modelValue === item
              ? 'border-primary bg-primary-soft text-primary'
              : 'border-transparent bg-subtle text-fg-secondary hover:border-default hover:text-primary'
          "
          :title="item"
          @click="handleSelect(item)"
        >
          <AppIcon :icon="item" size="md" />
        </button>
      </div>

      <p class="border-t border-border-subtle pt-2 text-caption text-fg-muted">
        支持从上方输入任意 Iconify 图标名称
      </p>
    </div>
  </el-popover>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { PRESET_ICONS } from '@/assets/icons'
import AppIcon from './AppIcon.vue'

defineProps<{
  placeholder?: string
}>()

const modelValue = defineModel<string>({ default: '' })
const popoverVisible = ref(false)
const keyword = ref('')

const filteredIcons = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  const list = q ? PRESET_ICONS.filter((item) => item.toLowerCase().includes(q)) : PRESET_ICONS
  return list.slice(0, 84)
})

function handleSelect(icon: string): void {
  modelValue.value = icon
  popoverVisible.value = false
}
</script>
