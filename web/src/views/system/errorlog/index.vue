<template>
  <PageContainer title="异常日志">
    <template #action>
      <el-button
        v-permission="'system:errorlog:export'"
        type="primary"
        plain
        :loading="exporting"
        @click="handleExport"
      >
        <AppIcon icon="mdi:download-outline" size="sm" class="mr-1.5" />
        导出 CSV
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
          placeholder="处理状态"
        >
          <el-option
            v-for="opt in STATUS_OPTIONS"
            :key="opt.value"
            :label="opt.labelKey"
            :value="opt.value"
          />
        </el-select>
        <el-input
          v-model="queryItems.exception_name"
          clearable
          class="w-44!"
          placeholder="异常类名"
        />
        <el-input
          v-model="queryItems.trace_id"
          clearable
          class="w-44!"
          placeholder="TraceID"
        />
        <el-date-picker
          v-model="datetimeRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          start-placeholder="开始时间"
          end-placeholder="结束时间"
          class="w-88!"
        />
      </template>

      <el-table-column prop="exception_name" label="异常类名" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="font-medium text-danger">{{ row.exception_name }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="exception_message" label="异常信息" min-width="200" show-overflow-tooltip />
      <el-table-column prop="request_method" label="请求方法" width="95" align="center">
        <template #default="{ row }">
          <el-tag type="info" size="small" effect="light">{{ row.request_method || '-' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="request_url" label="请求 URL" min-width="180" show-overflow-tooltip />
      <el-table-column prop="process_status" label="处理状态" width="105" align="center">
        <template #default="{ row }">
          <el-tag :type="resolveStatusTagType(row.process_status)" size="small" effect="light">
            {{ resolveStatusLabel(row.process_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="trace_id" label="TraceID" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.trace_id || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="发生时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="230" align="center" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDetail(row as ErrorLogItem)">
            堆栈详情
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:errorlog:process') && row.process_status !== 1"
            title="确认将该异常日志标记为「已处理」吗？"
            @confirm="handleProcess(row.id, 1)"
          >
            <template #reference>
              <el-button type="success" link :loading="processingId === row.id">
                标记已处理
              </el-button>
            </template>
          </el-popconfirm>
          <el-popconfirm
            v-if="hasPerm('system:errorlog:process') && row.process_status !== 2"
            title="确认将异常日志标记为「已忽略」吗？"
            @confirm="handleProcess(row.id, 2)"
          >
            <template #reference>
              <el-button type="warning" link :loading="processingId === row.id">
                忽略
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <el-drawer
      v-model="drawerVisible"
      title="异常日志详情"
      size="720px"
      destroy-on-close
    >
      <div v-if="detailLoading && !activeDetail" class="py-10 text-center text-fg-muted">
        加载中...
      </div>
      <div v-else-if="activeDetail" class="space-y-5">
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">异常元数据</h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="异常类名">
              <span class="font-semibold text-danger">{{ activeDetail.exception_name }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="处理状态">
              <el-tag :type="resolveStatusTagType(activeDetail.process_status)" size="small">
                {{ resolveStatusLabel(activeDetail.process_status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="请求方法">
              {{ activeDetail.request_method || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="请求 IP">
              {{ activeDetail.user_ip || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="发生时间">
              {{ formatDateTime(activeDetail.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="处理时间">
              {{ formatDateTime(activeDetail.process_time) }}
            </el-descriptions-item>
            <el-descriptions-item label="处理人 ID">
              {{ activeDetail.process_user_id ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="TraceID">
              <span class="break-all">{{ activeDetail.trace_id || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="请求 URL" :span="2">
              <span class="break-all">{{ activeDetail.request_url || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="User-Agent" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ activeDetail.user_agent || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="异常信息" :span="2">
              <span class="break-all text-danger">{{ activeDetail.exception_message || '-' }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <section v-if="activeDetail.request_params">
          <h3 class="mb-3 text-subtitle font-semibold text-fg">请求参数</h3>
          <pre class="app-scroll max-h-56 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.request_params)
          }}</pre>
        </section>

        <section>
          <div class="mb-3 flex items-center justify-between">
            <h3 class="text-subtitle font-semibold text-fg">完整异常堆栈</h3>
            <el-button
              v-if="activeDetail.exception_stack_trace"
              size="small"
              @click="copyStackTrace(activeDetail.exception_stack_trace)"
            >
              <AppIcon icon="mdi:content-copy" size="xs" class="mr-1" />
              复制堆栈
            </el-button>
          </div>
          <pre class="app-scroll max-h-96 whitespace-pre-wrap break-all rounded-lg border border-default bg-subtle p-3 font-mono text-caption text-fg">{{
            activeDetail.exception_stack_trace || '暂无数据'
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
            忽略
          </el-button>
          <el-button
            v-if="activeDetail.process_status !== 1"
            type="success"
            :loading="processingId === activeDetail.id"
            @click="handleProcess(activeDetail.id, 1)"
          >
            标记已处理
          </el-button>
        </div>
      </div>
    </el-drawer>
  </PageContainer>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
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
  { value: 0, labelKey: '未处理' },
  { value: 1, labelKey: '已处理' },
  { value: 2, labelKey: '已忽略' },
]

const STATUS_TAG_MAP: Record<ErrorProcessStatusValue, 'warning' | 'success' | 'info'> = {
  0: 'warning',
  1: 'success',
  2: 'info',
}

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
  return matched ? matched.labelKey : String(status)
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
    feedback.message.success(res.msg || '异常日志处理状态已更新')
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
  feedback.message.success('复制成功')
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
    feedback.message.success('异常日志导出成功')
  } catch (err) {
    const message = err instanceof Error ? err.message : '服务器异常，请稍后重试'
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
