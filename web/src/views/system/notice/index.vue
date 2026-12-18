<template>
  <PageContainer :title="t('views.notice.title')">
    <div class="rounded-xl border border-default bg-surface p-4 shadow-card">
      <el-tabs
        :model-value="activeTab"
        @tab-change="(name) => (activeTab = String(name) as NoticeTabName)"
      >
        <el-tab-pane
          v-for="tab in NOTICE_TABS"
          :key="tab.name"
          :name="tab.name"
          :label="t(tab.labelKey)"
        >
          <component :is="tab.component" v-if="activeTab === tab.name" />
        </el-tab-pane>
      </el-tabs>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { ref, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import PageContainer from '@/components/page/PageContainer.vue'
import NoticeTab from './components/NoticeTab.vue'
import NotifyRecordTab from './components/NotifyRecordTab.vue'
import NotifyTemplateTab from './components/NotifyTemplateTab.vue'

defineOptions({ name: '通知公告' })

type NoticeTabName = 'notice' | 'template' | 'record'

const NOTICE_TABS: ReadonlyArray<{
  name: NoticeTabName
  labelKey: string
  component: Component
}> = [
  { name: 'notice', labelKey: 'views.notice.tabs.notice', component: NoticeTab },
  { name: 'template', labelKey: 'views.notice.tabs.template', component: NotifyTemplateTab },
  { name: 'record', labelKey: 'views.notice.tabs.record', component: NotifyRecordTab },
]

const { t } = useI18n()
const activeTab = ref<NoticeTabName>('notice')
</script>
