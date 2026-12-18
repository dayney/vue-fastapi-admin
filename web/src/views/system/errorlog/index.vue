<template>
  <PageContainer :title="t('views.errorlog.title')">
    <template #action>
      <el-button
        v-permission="'system:errorlog:export'"
        type="primary"
        plain
        :loading="exporting"
        @click="handleExport"
      >
        <AppIcon icon="mdi:download-outline" size="sm" class="mr-1.5" />
        {{ t('views.errorlog.exportBtn') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="errorLogApi.getList"
      @reset="handleResetExtra"
    >
      <template #queryBar>
        <el-select
          v-model="queryItems.process_status"
          clearable
          class="w-36!"
          :placeholder="t('views.errorlog.processStatusPlaceholder')"
        >
          <el-option
            v-for="opt in STATUS_OPTIONS"
            :key="opt.value"
            :label="t(opt.labelKey)"
            :value="opt.value"
          />
        </el-select>
        <el-input
          v-model="queryItems.exception_name"
          clearable
          class="w-44!"
          :placeholder="t('views.errorlog.exceptionNamePlaceholder')"
        />
        <el-input
          v-model="queryItems.trace_id"
          clearable
          class="w-44!"
          :placeholder="t('views.errorlog.traceIdPlaceholder')"
        />
        <el-date-picker
          v-model="datetimeRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          :start-placeholder="t('views.errorlog.startTimePlaceholder')"
          :end-placeholder="t('views.errorlog.endTimePlaceholder')"
          class="w-88!"
        />
      </template>

      <el-table-column prop="exception_name" :label="t('views.errorlog.exceptionName')" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="font-medium text-danger">{{ row.exception_name }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="exception_message" :label="t('views.errorlog.exceptionMessage')" min-width="200" show-overflow-tooltip />
      <el-table-column prop="request_method" :label="t('views.errorlog.requestMethod')" width="95" align="center">
        <template #default="{ row }">
          <el-tag type="info" size="small" effect="light">{{ row.request_method || '-' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="request_url" :label="t('views.errorlog.requestUrl')" min-width="180" show-overflow-tooltip />
      <el-table-column prop="process_status" :label="t('views.errorlog.processStatus')" width="105" align="center">
        <template #default="{ row }">
          <el-tag :type="resolveStatusTagType(row.process_status)" size="small" effect="light">
            {{ resolveStatusLabel(row.process_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="trace_id" :label="t('views.errorlog.traceId')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.trace_id || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="created_at" :label="t('views.errorlog.createdAt')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="230" align="center" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDetail(row as ErrorLogItem)">
            {{ t('views.errorlog.detailBtn') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:errorlog:process') && row.process_status !== 1"
            :title="t('views.errorlog.markProcessedConfirm')"
            @confirm="handleProcess(row.id, 1)"
          >
            <template #reference>
              <el-button type="success" link :loading="processingId === row.id">
                {{ t('views.errorlog.markProcessedBtn') }}
              </el-button>
            </template>
          </el-popconfirm>
          <el-popconfirm
            v-if="hasPerm('system:errorlog:process') && row.process_status !== 2"
            :title="t('views.errorlog.markIgnoredConfirm')"
            @confirm="handleProcess(row.id, 2)"
          >
            <template #reference>
              <el-button type="warning" link :loading="processingId === row.id">
                {{ t('views.errorlog.markIgnoredBtn') }}
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <el-drawer
      v-model="drawerVisible"
      :title="t('views.errorlog.drawerTitle')"
      size="720px"
      destroy-on-close
    >
      <div v-if="detailLoading && !activeDetail" class="py-10 text-center text-fg-muted">
        {{ t('common.loading') }}
      </div>
      <div v-else-if="activeDetail" class="space-y-5">
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">{{ t('views.errorlog.basicSection') }}</h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item :label="t('views.errorlog.exceptionName')">
              <span class="font-semibold text-danger">{{ activeDetail.exception_name }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.processStatus')">
              <el-tag :type="resolveStatusTagType(activeDetail.process_status)" size="small">
                {{ resolveStatusLabel(activeDetail.process_status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.requestMethod')">
              {{ activeDetail.request_method || '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.userIp')">
              {{ activeDetail.user_ip || '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.createdAt')">
              {{ formatDateTime(activeDetail.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.processTime')">
              {{ formatDateTime(activeDetail.process_time) }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.processUserId')">
              {{ activeDetail.process_user_id ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.traceId')">
              <span class="break-all">{{ activeDetail.trace_id || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.requestUrl')" :span="2">
              <span class="break-all">{{ activeDetail.request_url || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.userAgent')" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ activeDetail.user_agent || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.errorlog.exceptionMessage')" :span="2">
              <span class="break-all text-danger">{{ activeDetail.exception_message || '-' }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <section v-if="activeDetail.request_params">
          <h3 class="mb-3 text-subtitle font-semibold text-fg">{{ t('views.errorlog.requestParamsSection') }}</h3>
          <pre class="app-scroll max-h-56 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.request_params)
          }}</pre>
        </section>

        <section>
          <div class="mb-3 flex items-center justify-between">
            <h3 class="text-subtitle font-semibold text-fg">{{ t('views.errorlog.stackTraceSection') }}</h3>
            <el-button
              v-if="activeDetail.exception_stack_trace"
              size="small"
              @click="copyStackTrace(activeDetail.exception_stack_trace)"
            >
              <AppIcon icon="mdi:content-copy" size="xs" class="mr-1" />
              {{ t('views.errorlog.copyStackBtn') }}
            </el-button>
          </div>
          <pre class="app-scroll max-h-96 whitespace-pre-wrap break-all rounded-lg border border-default bg-subtle p-3 font-mono text-caption text-fg">{{
            activeDetail.exception_stack_trace || t('common.noData')
          }}</pre>
        </section>

        <div
          v-if="hasPerm('system:errorlog:process')"
          class="flex justify-end gap-2 border-t border-default pt-4"
        >
          <el-button
            v-if="activeDetail.process_status !== 2"
            type="warning"
            plain
            :loading="processingId === activeDetail.id"
            @click="handleProcess(activeDetail.id, 2)"
          >
            {{ t('views.errorlog.markIgnoredBtn') }}
          </el-button>
          <el-button
            v-if="activeDetail.process_status !== 1"
            type="success"
            :loading="processingId === activeDetail.id"
            @click="handleProcess(activeDetail.id, 1)"
          >
            {{ t('views.errorlog.markProcessedBtn') }}
          </el-button>
        </div>
      </div>
    </el-drawer>
  </PageContainer>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  errorLogApi,
  type ErrorLogItem,
  type ErrorLogQuery,
  type ErrorProcessStatusValue,
} from '@/api/logs'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime, safeFormatJson } from '@/utils/format'

defineOptions({ name: 'SystemErrorLog' })

const STATUS_OPTIONS: ReadonlyArray<{ value: ErrorProcessStatusValue; labelKey: string }> = [
  { value: 0, labelKey: 'views.errorlog.statusUnprocessed' },
  { value: 1, labelKey: 'views.errorlog.statusProcessed' },
  { value: 2, labelKey: 'views.errorlog.statusIgnored' },
]

const STATUS_TAG_MAP: Record<ErrorProcessStatusValue, 'warning' | 'success' | 'info'> = {
  0: 'warning',
  1: 'success',
  2: 'info',
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<ErrorLogItem> | null>(null)
const queryItems = ref<ErrorLogQuery>({})
const datetimeRange = ref<[string, string] | null>(null)
const exporting = ref(false)
const processingId = ref<number | null>(null)

const drawerVisible = ref(false)
const detailLoading = ref(false)
const activeDetail = ref<ErrorLogItem | null>(null)

function resolveStatusTagType(status: ErrorProcessStatusValue): 'warning' | 'success' | 'info' {
  return STATUS_TAG_MAP[status] ?? 'info'
}

function resolveStatusLabel(status: ErrorProcessStatusValue): string {
  const matched = STATUS_OPTIONS.find((opt) => opt.value === status)
  return matched ? t(matched.labelKey) : String(status)
}

watch(datetimeRange, (value) => {
  if (value && value.length === 2) {
    queryItems.value.start_time = value[0]
    queryItems.value.end_time = value[1]
  } else {
    queryItems.value.start_time = undefined
    queryItems.value.end_time = undefined
  }
})

function handleResetExtra(): void {
  datetimeRange.value = null
  queryItems.value.start_time = undefined
  queryItems.value.end_time = undefined
}

async function openDetail(row: ErrorLogItem): Promise<void> {
  activeDetail.value = row
  drawerVisible.value = true
  detailLoading.value = true
  try {
    const res = await errorLogApi.getById({ id: row.id })
    activeDetail.value = res.data
  } finally {
    detailLoading.value = false
  }
}

async function handleProcess(id: number, processStatus: 1 | 2): Promise<void> {
  processingId.value = id
  try {
    const res = await errorLogApi.process({ id, process_status: processStatus })
    feedback.message.success(res.msg || t('views.errorlog.processSuccess'))
    if (activeDetail.value?.id === id) {
      activeDetail.value = res.data
    }
    await tableRef.value?.reload()
  } finally {
    processingId.value = null
  }
}

async function copyStackTrace(stack: string): Promise<void> {
  await navigator.clipboard.writeText(stack)
  feedback.message.success(t('common.copySuccess'))
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    await errorLogApi.exportCsv({
      process_status: queryItems.value.process_status,
      exception_name: queryItems.value.exception_name,
      trace_id: queryItems.value.trace_id,
      start_time: queryItems.value.start_time,
      end_time: queryItems.value.end_time,
    })
    feedback.message.success(t('views.errorlog.exportSuccess'))
  } catch (err) {
    const message = err instanceof Error ? err.message : t('http.serverError')
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
