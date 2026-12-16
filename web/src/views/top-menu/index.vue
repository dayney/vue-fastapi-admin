<template>
  <PageContainer :title="t('views.topMenu.title')">
    <div class="rounded-xl border border-default bg-surface p-6 shadow-card">
      <div class="flex items-start gap-4">
        <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
          <AppIcon icon="material-symbols:featured-play-list-outline" size="lg" />
        </span>
        <div>
          <h2 class="text-subtitle font-semibold text-fg">{{ t('views.topMenu.title') }}</h2>
          <p class="mt-1.5 text-body text-fg-secondary">{{ t('views.topMenu.description') }}</p>
        </div>
      </div>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'

defineOptions({ name: '一级菜单' })

const { t } = useI18n()
</script>
