<template>
  <PageContainer title="通知公告与站内信">
    <div class="rounded-xl border border-default bg-surface p-4 shadow-card">
      <el-tabs
        :model-value="activeTab"
        @tab-change="(name) => (activeTab = String(name) as NoticeTabName)"
      >
        <el-tab-pane
          v-for="tab in NOTICE_TABS"
          :key="tab.name"
          :name="tab.name"
          :label="tab.labelKey"
        >
          <component :is="tab.component" v-if="activeTab === tab.name" />
        </el-tab-pane>
      </el-tabs>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { ref, type Component } from 'vue'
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
  { name: 'notice', labelKey: '通知公告', component: NoticeTab },
  { name: 'template', labelKey: '站内信模板', component: NotifyTemplateTab },
  { name: 'record', labelKey: '站内信记录', component: NotifyRecordTab },
]

const activeTab = ref<NoticeTabName>('notice')
</script>
