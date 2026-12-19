<template>
  <div class="flex h-full min-h-96 flex-col items-center justify-center bg-canvas p-6 text-center">
    <AppIcon :icon="icon" size="illustration" class="h-64 w-64 text-primary" />
    <h1 class="mt-4 text-hero font-bold text-fg">{{ statusCode }}</h1>
    <h2 class="mt-2 text-heading font-semibold text-fg">{{ titleKey }}</h2>
    <p class="mt-2 max-w-md text-body text-fg-secondary">{{ descKey }}</p>
    <el-button type="primary" class="mt-6" @click="router.replace('/')">
      返回工作台
    </el-button>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import AppIcon from '@/components/icon/AppIcon.vue'

defineProps<{
  statusCode: string
  icon: string
  titleKey: string
  descKey: string
}>()

const router = useRouter()
</script>
