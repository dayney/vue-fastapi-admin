<template>
  <PageContainer :title="t('views.auditlog.title')">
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
          :placeholder="t('views.auditlog.usernamePlaceholder')"
        />
        <el-input
          v-model="queryItems.module"
          clearable
          class="w-36!"
          :placeholder="t('views.auditlog.modulePlaceholder')"
        />
        <el-input
          v-model="queryItems.summary"
          clearable
          class="w-40!"
          :placeholder="t('views.auditlog.summaryPlaceholder')"
        />
        <el-select
          v-model="queryItems.method"
          clearable
          class="w-32!"
          :placeholder="t('views.auditlog.methodPlaceholder')"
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
          :placeholder="t('views.auditlog.pathPlaceholder')"
        />
        <el-input
          v-model="queryItems.trace_id"
          clearable
          class="w-44!"
          :placeholder="t('views.auditlog.traceIdPlaceholder')"
        />
        <el-input
          v-model="queryItems.status"
          clearable
          class="w-28!"
          :placeholder="t('views.auditlog.statusPlaceholder')"
        />
        <el-date-picker
          v-model="datetimeRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          :start-placeholder="t('views.auditlog.startTimePlaceholder')"
          :end-placeholder="t('views.auditlog.endTimePlaceholder')"
          class="w-88!"
        />
      </template>

      <template #default="{ isColVisible }">
        <el-table-column
          v-if="isColVisible('username')"
          prop="username"
          :label="t('views.auditlog.username')"
          min-width="105"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('summary')"
          prop="summary"
          :label="t('views.auditlog.summary')"
          min-width="140"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('module')"
          prop="module"
          :label="t('views.auditlog.module')"
          min-width="105"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('method')"
          prop="method"
          :label="t('views.auditlog.method')"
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
          :label="t('views.auditlog.path')"
          min-width="170"
          show-overflow-tooltip
        />
        <el-table-column
          v-if="isColVisible('status')"
          prop="status"
          :label="t('views.auditlog.status')"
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
          :label="t('views.auditlog.userIp')"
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
          :label="t('views.auditlog.userAgent')"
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
          :label="t('views.auditlog.traceId')"
          min-width="150"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <button
              v-if="row.trace_id"
              type="button"
              class="inline-flex max-w-full items-center gap-1 truncate font-mono text-caption text-primary hover:underline"
              :title="t('views.auditlog.copyTraceId')"
              @click="copyTraceId(row.trace_id)"
            >
              <span class="truncate">{{ row.trace_id }}</span>
            </button>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('request_args')"
          :label="t('views.auditlog.requestBody')"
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
                safeFormatJson(row.request_args) || t('common.noData')
              }}</pre>
            </el-popover>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('response_body')"
          :label="t('views.auditlog.responseBody')"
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
                safeFormatJson(row.response_body) || t('common.noData')
              }}</pre>
            </el-popover>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('response_time')"
          :label="t('views.auditlog.responseTime')"
          width="90"
          align="center"
        >
          <template #default="{ row }">
            <span class="text-caption text-fg-secondary">
              {{ t('views.auditlog.secondsUnit', { time: row.response_time }) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColVisible('created_at')"
          :label="t('views.auditlog.createdAt')"
          min-width="165"
          align="center"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column :label="t('common.actions')" width="80" align="center" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link @click="openDetail(row as AuditLogItem)">
              {{ t('views.auditlog.detailBtn') }}
            </el-button>
          </template>
        </el-table-column>
      </template>
    </CrudTable>

    <el-drawer
      v-model="drawerVisible"
      :title="t('views.auditlog.drawerTitle')"
      size="640px"
      destroy-on-close
    >
      <div v-if="activeDetail" class="space-y-5">
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">{{ t('views.auditlog.basicSection') }}</h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item :label="t('views.auditlog.username')">
              {{ activeDetail.username || '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.module')">
              {{ activeDetail.module || '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.method')">
              <el-tag :type="resolveMethodTagType(activeDetail.method)" size="small">
                {{ activeDetail.method }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.status')">
              <el-tag :type="activeDetail.status >= 400 ? 'danger' : 'success'" size="small">
                {{ activeDetail.status }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.userIp')">
              {{ activeDetail.user_ip || '-' }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.createdAt')">
              {{ formatDateTime(activeDetail.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.path')" :span="2">
              <span class="break-all">{{ activeDetail.path }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.traceId')" :span="2">
              <span class="break-all font-mono">{{ activeDetail.trace_id || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.auditlog.userAgent')" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ activeDetail.user_agent || '-' }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <section>
          <h3 class="mb-2 text-subtitle font-semibold text-fg">{{ t('views.auditlog.requestBody') }}</h3>
          <pre class="app-scroll max-h-60 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.request_args) || t('common.noData')
          }}</pre>
        </section>

        <section>
          <h3 class="mb-2 text-subtitle font-semibold text-fg">{{ t('views.auditlog.responseBody') }}</h3>
          <pre class="app-scroll max-h-60 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.response_body) || t('common.noData')
          }}</pre>
        </section>
      </div>
    </el-drawer>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import dayjs from 'dayjs'
import { useI18n } from 'vue-i18n'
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

const { t } = useI18n()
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
  { key: 'username', label: t('views.auditlog.username') },
  { key: 'summary', label: t('views.auditlog.summary') },
  { key: 'module', label: t('views.auditlog.module') },
  { key: 'method', label: t('views.auditlog.method') },
  { key: 'path', label: t('views.auditlog.path') },
  { key: 'status', label: t('views.auditlog.status') },
  { key: 'user_ip', label: t('views.auditlog.userIp') },
  { key: 'user_agent', label: t('views.auditlog.userAgent') },
  { key: 'trace_id', label: t('views.auditlog.traceId') },
  { key: 'request_args', label: t('views.auditlog.requestBody') },
  { key: 'response_body', label: t('views.auditlog.responseBody') },
  { key: 'response_time', label: t('views.auditlog.responseTime') },
  { key: 'created_at', label: t('views.auditlog.createdAt') },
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
  feedback.message.success(t('common.copySuccess'))
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
