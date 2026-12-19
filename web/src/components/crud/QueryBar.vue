<template>
  <div class="mb-4 rounded-xl border border-default bg-surface p-4 shadow-card">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div class="flex flex-wrap items-center gap-3">
        <slot />
      </div>

      <div class="flex shrink-0 items-center gap-2">
        <el-button @click="emit('reset')">
          <AppIcon icon="mdi:refresh" size="sm" class="mr-1" />
          重置
        </el-button>
        <el-button type="primary" @click="emit('search')">
          <AppIcon icon="mdi:magnify" size="sm" class="mr-1" />
          搜索
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import AppIcon from '@/components/icon/AppIcon.vue'

const emit = defineEmits<{
  search: []
  reset: []
}>()

</script>
