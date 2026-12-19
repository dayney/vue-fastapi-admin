<template>
  <PageContainer title="审计日志">
    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="fetchAuditLogs"
      column-storage-key="system-auditlog"
      :configurable-columns="configurableColumns"
      @reset="handleResetExtra"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.username"
          clearable
          class="w-36!"
          placeholder="请输入用户名称"
        />
        <el-input
          v-model="queryItems.module"
          clearable
          class="w-36!"
          placeholder="请输入功能模块"
        />
        <el-input
          v-model="queryItems.summary"
          clearable
          class="w-40!"
          placeholder="请输入接口概要"
        />
        <el-select
          v-model="queryItems.method"
          clearable
          class="w-32!"
          placeholder="请选择请求方法"
        >
          <el-option
            v-for="method in HTTP_METHODS"
            :key="method"
            :label="method"
            :value="method"
          />
        </el-select>
        <el-input
          v-model="queryItems.path"
          clearable
          class="w-40!"
          placeholder="请输入请求路径"
        />
        <el-input
          v-model="queryItems.trace_id"
          clearable
          class="w-44!"
          placeholder="请输入链路追踪 ID"
        />
        <el-input
          v-model="queryItems.status"
          clearable
          class="w-28!"
          placeholder="请输入状态码"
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

      <template #default="{ isColVisible }">
        <el-table-column
          v-if="isColVisible('username')"
          prop="username"
          label="用户名称"
          min-width="105"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('summary')"
          prop="summary"
          label="接口概要"
          min-width="140"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('module')"
          prop="module"
          label="功能模块"
          min-width="105"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('method')"
          prop="method"
          label="请求方法"
          width="95"
          align="center"
        >
          <template #default="{ row }">
            <el-tag :type="resolveMethodTagType(row.method)" size="small" effect="light">
              {{ row.method }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('path')"
          prop="path"
          label="请求路径"
          min-width="170"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('status')"
          prop="status"
          label="状态码"
          width="90"
          align="center"
        >
          <template #default="{ row }">
            <el-tag :type="row.status >= 400 ? 'danger' : 'success'" size="small">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('user_ip')"
          prop="user_ip"
          label="请求 IP"
          min-width="125"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            {{ row.user_ip || '-' }}
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('user_agent')"
          prop="user_agent"
          label="User-Agent"
          min-width="180"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            {{ row.user_agent || '-' }}
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('trace_id')"
          prop="trace_id"
          label="链路 ID"
          min-width="150"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <button
              v-if="row.trace_id"
              type="button"
              class="inline-flex max-w-full items-center gap-1 truncate font-mono text-caption text-primary hover:underline"
              title="复制 TraceID"
              @click="copyTraceId(row.trace_id)"
            >
              <span class="truncate">{{ row.trace_id }}</span>
            </button>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('request_args')"
          label="请求参数"
          width="90"
          align="center"
        >
          <template #default="{ row }">
            <el-popover placement="left" :width="440" trigger="hover">
              <template #reference>
                <button
                  type="button"
                  class="inline-flex h-7 w-7 items-center justify-center rounded-md text-fg-secondary transition-colors hover:bg-subtle hover:text-primary"
                >
                  <AppIcon icon="carbon:data-view" size="md" />
                </button>
              </template>
              <pre class="app-scroll max-h-80 rounded-lg bg-subtle p-3 text-caption text-fg">{{
                safeFormatJson(row.request_args) || '暂无数据'
              }}</pre>
            </el-popover>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('response_body')"
          label="响应结果"
          width="90"
          align="center"
        >
          <template #default="{ row }">
            <el-popover placement="left" :width="440" trigger="hover">
              <template #reference>
                <button
                  type="button"
                  class="inline-flex h-7 w-7 items-center justify-center rounded-md text-fg-secondary transition-colors hover:bg-subtle hover:text-primary"
                >
                  <AppIcon icon="carbon:data-view" size="md" />
                </button>
              </template>
              <pre class="app-scroll max-h-80 rounded-lg bg-subtle p-3 text-caption text-fg">{{
                safeFormatJson(row.response_body) || '暂无数据'
              }}</pre>
            </el-popover>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('response_time')"
          label="耗时"
          width="90"
          align="center"
        >
          <template #default="{ row }">
            <span class="text-caption text-fg-secondary">
              {{ `${row.response_time} s` }}
            </span>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('created_at')"
          label="操作时间"
          min-width="165"
          align="center"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="80" align="center" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link @click="openDetail(row as AuditLogItem)">
              详情
            </el-button>
          </template>
        </el-table-column>
      </template>
    </CrudTable>

    <el-drawer
      v-model="drawerVisible"
      title="审计日志详情"
      size="640px"
      destroy-on-close
    >
      <div v-if="activeDetail" class="space-y-5">
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">请求元数据</h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="用户名称">
              {{ activeDetail.username || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="功能模块">
              {{ activeDetail.module || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="请求方法">
              <el-tag :type="resolveMethodTagType(activeDetail.method)" size="small">
                {{ activeDetail.method }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="状态码">
              <el-tag :type="activeDetail.status >= 400 ? 'danger' : 'success'" size="small">
                {{ activeDetail.status }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="请求 IP">
              {{ activeDetail.user_ip || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="操作时间">
              {{ formatDateTime(activeDetail.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="请求路径" :span="2">
              <span class="break-all">{{ activeDetail.path }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="链路 ID" :span="2">
              <span class="break-all font-mono">{{ activeDetail.trace_id || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="User-Agent" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ activeDetail.user_agent || '-' }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <section>
          <h3 class="mb-2 text-subtitle font-semibold text-fg">请求参数</h3>
          <pre class="app-scroll max-h-60 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.request_args) || '暂无数据'
          }}</pre>
        </section>

        <section>
          <h3 class="mb-2 text-subtitle font-semibold text-fg">响应结果</h3>
          <pre class="app-scroll max-h-60 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.response_body) || '暂无数据'
          }}</pre>
        </section>
      </div>
    </el-drawer>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import dayjs from 'dayjs'
import { auditLogApi } from '@/api'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import type { CrudTableExpose } from '@/types/crud'
import type { AuditLogItem, AuditLogQuery, HttpMethod } from '@/types/system'
import { feedback } from '@/utils/feedback'
import { formatDateTime, safeFormatJson } from '@/utils/format'

defineOptions({ name: '审计日志' })

const HTTP_METHODS: readonly HttpMethod[] = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']

const METHOD_TAG_MAP: Record<string, 'primary' | 'success' | 'warning' | 'danger' | 'info'> = {
  GET: 'primary',
  POST: 'success',
  PUT: 'warning',
  PATCH: 'warning',
  DELETE: 'danger',
}

function getDefaultDayRange(): [string, string] {
  const today = dayjs().format('YYYY-MM-DD')
  return [`${today} 00:00:00`, `${today} 23:59:59`]
}

const tableRef = ref<CrudTableExpose<AuditLogItem> | null>(null)
const initialRange = getDefaultDayRange()
const datetimeRange = ref<[string, string] | null>([...initialRange])

const queryItems = ref<AuditLogQuery>({
  start_time: initialRange[0],
  end_time: initialRange[1],
})

const drawerVisible = ref(false)
const activeDetail = ref<AuditLogItem | null>(null)

const configurableColumns = computed(() => [
  { key: 'username', label: '用户名称' },
  { key: 'summary', label: '接口概要' },
  { key: 'module', label: '功能模块' },
  { key: 'method', label: '请求方法' },
  { key: 'path', label: '请求路径' },
  { key: 'status', label: '状态码' },
  { key: 'user_ip', label: '请求 IP' },
  { key: 'user_agent', label: 'User-Agent' },
  { key: 'trace_id', label: '链路 ID' },
  { key: 'request_args', label: '请求参数' },
  { key: 'response_body', label: '响应结果' },
  { key: 'response_time', label: '耗时' },
  { key: 'created_at', label: '操作时间' },
])

function normalizeStatusQuery(status: AuditLogQuery['status']): number | undefined {
  if (status === null || status === undefined) return undefined
  if (typeof status === 'number') {
    return Number.isInteger(status) ? status : undefined
  }
  const trimmed = status.trim()
  if (!trimmed) return undefined
  const parsed = Number(trimmed)
  return Number.isInteger(parsed) ? parsed : undefined
}

function fetchAuditLogs(params: AuditLogQuery) {
  return auditLogApi.getList({
    ...params,
    status: normalizeStatusQuery(params.status),
  })
}

function resolveMethodTagType(method: string) {
  return METHOD_TAG_MAP[method.toUpperCase()] ?? 'info'
}

function handleDateRangeChange(value: [string, string] | null): void {
  if (value && value.length === 2) {
    queryItems.value.start_time = value[0]
    queryItems.value.end_time = value[1]
  } else {
    queryItems.value.start_time = undefined
    queryItems.value.end_time = undefined
  }
}

watch(datetimeRange, (value) => {
  handleDateRangeChange(value)
})

function handleResetExtra(): void {
  const range = getDefaultDayRange()
  datetimeRange.value = [...range]
  queryItems.value.start_time = range[0]
  queryItems.value.end_time = range[1]
}

function openDetail(row: AuditLogItem): void {
  activeDetail.value = row
  drawerVisible.value = true
}

async function copyTraceId(traceId: string): Promise<void> {
  await navigator.clipboard.writeText(traceId)
  feedback.message.success('复制成功')
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
