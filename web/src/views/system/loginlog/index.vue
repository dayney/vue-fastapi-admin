<template>
  <PageContainer :title="t('views.loginlog.title')">
    <template #action>
      <el-button
        v-permission="'system:loginlog:export'"
        type="primary"
        plain
        :loading="exporting"
        @click="handleExport"
      >
        <AppIcon icon="mdi:download-outline" size="sm" class="mr-1.5" />
        {{ t('views.loginlog.exportBtn') }}
      </el-button>
      <el-button
        v-permission="'system:loginlog:delete'"
        type="danger"
        plain
        :disabled="selectedIds.length === 0"
        :loading="deletingBatch"
        @click="handleBatchDelete"
      >
        <AppIcon icon="material-symbols:delete-outline" size="sm" class="mr-1.5" />
        {{ t('views.loginlog.batchDeleteBtn') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="loginLogApi.getList"
      @selection-change="handleSelectionChange"
      @reset="handleResetExtra"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.username"
          clearable
          class="w-36!"
          :placeholder="t('views.loginlog.usernamePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.log_type"
          dict-type="system_login_type"
          value-type="number"
          class="w-36!"
          :placeholder="t('views.loginlog.logTypePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.result"
          dict-type="system_login_result"
          value-type="number"
          class="w-40!"
          :placeholder="t('views.loginlog.resultPlaceholder')"
        />
        <el-input
          v-model="queryItems.user_ip"
          clearable
          class="w-36!"
          :placeholder="t('views.loginlog.ipPlaceholder')"
        />
        <el-date-picker
          v-model="datetimeRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          :start-placeholder="t('views.loginlog.startTimePlaceholder')"
          :end-placeholder="t('views.loginlog.endTimePlaceholder')"
          class="w-88!"
        />
      </template>

      <el-table-column type="selection" width="48" align="center" />
      <el-table-column prop="username" :label="t('views.loginlog.username')" min-width="115" show-overflow-tooltip />
      <el-table-column prop="log_type" :label="t('views.loginlog.logType')" width="110" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_login_type" :value="row.log_type" />
        </template>
      </el-table-column>
      <el-table-column prop="result" :label="t('views.loginlog.result')" width="125" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_login_result" :value="row.result" />
        </template>
      </el-table-column>
      <el-table-column prop="fail_reason" :label="t('views.loginlog.failReason')" min-width="160" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.fail_reason || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="user_ip" :label="t('views.loginlog.userIp')" min-width="130" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.user_ip || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="user_agent" :label="t('views.loginlog.userAgent')" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.user_agent || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="trace_id" :label="t('views.loginlog.traceId')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.trace_id || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="created_at" :label="t('views.loginlog.createdAt')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column
        v-if="hasPerm('system:loginlog:delete')"
        :label="t('common.actions')"
        width="90"
        align="center"
        fixed="right"
      >
        <template #default="{ row }">
          <el-popconfirm
            :title="t('common.deleteConfirm')"
            @confirm="handleDeleteSingle(row.id)"
          >
            <template #reference>
              <el-button type="danger" link>
                {{ t('common.delete') }}
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>
  </PageContainer>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { loginLogApi, type LoginLogItem, type LoginLogQuery } from '@/api/logs'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'SystemLoginLog' })

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<LoginLogItem> | null>(null)
const queryItems = ref<LoginLogQuery>({})
const datetimeRange = ref<[string, string] | null>(null)
const selectedIds = ref<number[]>([])
const exporting = ref(false)
const deletingBatch = ref(false)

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

function handleSelectionChange(rows: LoginLogItem[]): void {
  selectedIds.value = rows.map((item) => item.id)
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    await loginLogApi.exportCsv({
      username: queryItems.value.username,
      log_type: queryItems.value.log_type,
      result: queryItems.value.result,
      user_ip: queryItems.value.user_ip,
      start_time: queryItems.value.start_time,
      end_time: queryItems.value.end_time,
    })
    feedback.message.success(t('views.loginlog.exportSuccess'))
  } catch (err) {
    const message = err instanceof Error ? err.message : t('http.serverError')
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

async function handleDeleteSingle(id: number): Promise<void> {
  const res = await loginLogApi.delete({ id })
  feedback.message.success(res.msg || t('common.deleteSuccess'))
  await tableRef.value?.reload()
}

async function handleBatchDelete(): Promise<void> {
  if (selectedIds.value.length === 0) return
  await feedback.confirm(t('views.loginlog.batchDeleteConfirm', { count: selectedIds.value.length }))
  deletingBatch.value = true
  try {
    const res = await loginLogApi.delete({ ids: selectedIds.value })
    feedback.message.success(res.msg || t('common.deleteSuccess'))
    selectedIds.value = []
    await tableRef.value?.reload()
  } finally {
    deletingBatch.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
