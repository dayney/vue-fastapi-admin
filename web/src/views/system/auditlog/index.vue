<template>
  <PageContainer :title="t('views.auditlog.title')">
    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="auditLogApi.getList"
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

      <el-table-column prop="username" :label="t('views.auditlog.username')" min-width="105" show-overflow-tooltip />
      <el-table-column prop="summary" :label="t('views.auditlog.summary')" min-width="140" show-overflow-tooltip />
      <el-table-column prop="module" :label="t('views.auditlog.module')" min-width="105" show-overflow-tooltip />
      <el-table-column prop="method" :label="t('views.auditlog.method')" width="95" align="center">
        <template #default="{ row }">
          <el-tag :type="resolveMethodTagType(row.method)" size="small" effect="light">
            {{ row.method }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="path" :label="t('views.auditlog.path')" min-width="170" show-overflow-tooltip />
      <el-table-column prop="status" :label="t('views.auditlog.status')" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="row.status >= 400 ? 'danger' : 'success'" size="small">
            {{ row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="user_ip" :label="t('views.auditlog.userIp')" min-width="125" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.user_ip || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="trace_id" :label="t('views.auditlog.traceId')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.trace_id || '-' }}
        </template>
      </el-table-column>
      <el-table-column :label="t('views.auditlog.requestBody')" width="95" align="center">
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
      <el-table-column :label="t('views.auditlog.responseBody')" width="95" align="center">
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
      <el-table-column :label="t('views.auditlog.responseTime')" width="90" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{ t('views.auditlog.secondsUnit', { time: row.response_time }) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.auditlog.createdAt')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
    </CrudTable>
  </PageContainer>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import dayjs from 'dayjs'
import { useI18n } from 'vue-i18n'
import { auditLogApi } from '@/api'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import type { CrudTableExpose } from '@/types/crud'
import type { AuditLogItem, AuditLogQuery, HttpMethod } from '@/types/system'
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

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
