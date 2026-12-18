<template>
  <el-drawer
    v-model="visible"
    :title="drawerTitle"
    size="920px"
    destroy-on-close
  >
    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :extra-params="extraParams"
      :get-data="jobApi.getLogs"
      @reset="handleResetExtra"
    >
      <template #queryBar>
        <el-select
          v-model="queryItems.status"
          clearable
          class="w-36!"
          :placeholder="t('views.job.logStatusPlaceholder')"
        >
          <el-option
            v-for="opt in LOG_STATUS_OPTIONS"
            :key="opt.value"
            :label="t(opt.labelKey)"
            :value="opt.value"
          />
        </el-select>
        <el-date-picker
          v-model="datetimeRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          :start-placeholder="t('views.job.logStartTimePlaceholder')"
          :end-placeholder="t('views.job.logEndTimePlaceholder')"
          class="w-88!"
        />
      </template>

      <el-table-column prop="id" label="ID" width="75" align="center" />
      <el-table-column :label="t('views.job.handlerName')" min-width="150">
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.handler_name }}</code>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.job.logBeginTime')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.begin_time) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('views.job.logEndTime')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.end_time) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('views.job.logDuration')" width="100" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{ t('views.job.logDurationMs', { ms: row.duration ?? 0 }) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.job.logStatus')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="infra_job_status" :value="row.status" />
        </template>
      </el-table-column>
      <el-table-column :label="t('views.job.logResult')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="flex items-center justify-between gap-2">
            <span class="truncate text-caption text-fg-secondary">{{ row.result || '-' }}</span>
            <el-button
              v-if="row.result"
              type="primary"
              link
              size="small"
              @click="openResultDetail(row as JobLogItem)"
            >
              {{ t('views.job.logResultView') }}
            </el-button>
          </div>
        </template>
      </el-table-column>
    </CrudTable>

    <CrudDialog
      v-model:visible="resultVisible"
      :title="t('views.job.logResultTitle')"
      :show-footer="false"
      width="680px"
    >
      <pre class="app-scroll max-h-96 rounded-lg border border-border-subtle bg-subtle p-3 text-caption text-fg whitespace-pre-wrap break-all">{{
        activeResultText || t('common.noData')
      }}</pre>
    </CrudDialog>
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import dayjs from 'dayjs'
import { useI18n } from 'vue-i18n'
import { jobApi, type JobItem, type JobLogItem, type JobLogQuery } from '@/api/job'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictTag from '@/components/dict/DictTag.vue'
import type { CrudTableExpose } from '@/types/crud'
import { formatDateTime } from '@/utils/format'

const LOG_STATUS_OPTIONS: ReadonlyArray<{ value: number; labelKey: string }> = [
  { value: 2, labelKey: 'views.job.logStatusRunning' },
  { value: 3, labelKey: 'views.job.logStatusSuccess' },
  { value: 4, labelKey: 'views.job.logStatusFailed' },
]

const props = defineProps<{
  job: JobItem | null
}>()

const visible = defineModel<boolean>('visible', { default: false })

const { t } = useI18n()
const tableRef = ref<CrudTableExpose<JobLogItem> | null>(null)
const queryItems = ref<JobLogQuery>({})
const datetimeRange = ref<[string, string] | null>(null)
const resultVisible = ref(false)
const activeResultText = ref('')

const drawerTitle = computed(() =>
  props.job
    ? t('views.job.logsDrawerTitle', { name: props.job.name })
    : t('views.job.logsDrawerAllTitle'),
)

const extraParams = computed<Record<string, unknown>>(() =>
  props.job ? { job_id: props.job.id } : {},
)

watch(datetimeRange, (value) => {
  if (value && value.length === 2) {
    queryItems.value.start_time = dayjs(value[0]).toISOString()
    queryItems.value.end_time = dayjs(value[1]).toISOString()
  } else {
    queryItems.value.start_time = undefined
    queryItems.value.end_time = undefined
  }
})

watch(visible, async (open) => {
  if (open) {
    queryItems.value = {}
    datetimeRange.value = null
    await nextTick()
    void tableRef.value?.handleSearch()
  }
})

function handleResetExtra(): void {
  datetimeRange.value = null
  queryItems.value.start_time = undefined
  queryItems.value.end_time = undefined
}

function openResultDetail(row: JobLogItem): void {
  activeResultText.value = row.result ?? ''
  resultVisible.value = true
}
</script>
