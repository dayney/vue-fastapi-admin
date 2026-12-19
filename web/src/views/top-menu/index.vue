<template>
  <PageContainer title="一级菜单示例页">
    <div class="rounded-xl border border-default bg-surface p-6 shadow-card">
      <div class="flex items-start gap-4">
        <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
          <AppIcon icon="material-symbols:featured-play-list-outline" size="lg" />
        </span>
        <div>
          <h2 class="text-subtitle font-semibold text-fg">一级菜单示例页</h2>
          <p class="mt-1.5 text-body text-fg-secondary">该页面直接挂载在根级路由下，用于演示非目录嵌套的顶级菜单渲染。</p>
        </div>
      </div>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'

defineOptions({ name: '一级菜单' })

</script>
