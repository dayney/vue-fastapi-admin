<template>
  <PageContainer title="操作日志">
    <template #action>
      <el-button
        v-permission="'system:operatelog:export'"
        type="primary"
        plain
        :loading="exporting"
        @click="handleExport"
      >
        <AppIcon icon="mdi:download-outline" size="sm" class="mr-1.5" />
        导出 CSV
      </el-button>
      <el-button
        v-permission="'system:operatelog:delete'"
        type="danger"
        plain
        :disabled="selectedIds.length === 0"
        :loading="deletingBatch"
        @click="handleBatchDelete"
      >
        <AppIcon icon="material-symbols:delete-outline" size="sm" class="mr-1.5" />
        批量删除
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="operateLogApi.getList"
      @selection-change="handleSelectionChange"
      @reset="handleResetExtra"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.username"
          clearable
          class="w-36!"
          placeholder="操作人账号"
        />
        <el-input
          v-model="queryItems.type"
          clearable
          class="w-32!"
          placeholder="操作模块"
        />
        <DictSelect
          v-model="queryItems.sub_type"
          dict-type="system_operate_type"
          value-type="number"
          class="w-36!"
          placeholder="操作类型"
        />
        <el-select
          v-model="queryItems.success"
          clearable
          class="w-32!"
          placeholder="执行状态"
        >
          <el-option label="成功" :value="true" />
          <el-option label="失败" :value="false" />
        </el-select>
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

      <el-table-column type="selection" width="48" align="center" />
      <el-table-column prop="username" label="操作人" min-width="105" show-overflow-tooltip />
      <el-table-column prop="type" label="模块类型" min-width="105" show-overflow-tooltip />
      <el-table-column prop="sub_type" label="操作类型" width="105" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_operate_type" :value="row.sub_type" />
        </template>
      </el-table-column>
      <el-table-column prop="action" label="操作描述" min-width="200" show-overflow-tooltip />
      <el-table-column prop="success" label="状态" width="85" align="center">
        <template #default="{ row }">
          <el-tag :type="row.success ? 'success' : 'danger'" size="small" effect="light">
            {{ row.success ? '成功' : '失败' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="user_ip" label="请求 IP" min-width="125" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.user_ip || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="trace_id" label="TraceID" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.trace_id || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="操作时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="130" align="center" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDetail(row as OperateLogItem)">
            详情
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:operatelog:delete')"
            title="确定删除该记录吗？"
            @confirm="handleDeleteSingle(row.id)"
          >
            <template #reference>
              <el-button type="danger" link>
                删除
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <el-drawer
      v-model="drawerVisible"
      title="操作日志详情"
      size="680px"
      destroy-on-close
    >
      <div v-if="detailLoading && !activeDetail" class="py-10 text-center text-fg-muted">
        加载中...
      </div>
      <div v-else-if="activeDetail" class="space-y-5">
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">基本信息</h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="操作人">
              {{ activeDetail.username || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="模块类型">
              {{ activeDetail.type }}
            </el-descriptions-item>
            <el-descriptions-item label="操作类型">
              <DictTag dict-type="system_operate_type" :value="activeDetail.sub_type" />
            </el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="activeDetail.success ? 'success' : 'danger'" size="small">
                {{ activeDetail.success ? '成功' : '失败' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="业务 ID">
              {{ activeDetail.biz_id || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="请求 IP">
              {{ activeDetail.user_ip || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="请求方法">
              {{ activeDetail.request_method || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="操作时间">
              {{ formatDateTime(activeDetail.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="请求 URL" :span="2">
              <span class="break-all">{{ activeDetail.request_url || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="TraceID" :span="2">
              <span class="break-all">{{ activeDetail.trace_id || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="User-Agent" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ activeDetail.user_agent || '-' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="操作描述" :span="2">
              {{ activeDetail.action }}
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <!-- before / after 字段差异对照 -->
        <section>
          <h3 class="mb-3 text-subtitle font-semibold text-fg">字段变更对比（Before / After）</h3>
          <el-table v-if="diffRows.length > 0" :data="diffRows" border size="small" class="w-full">
            <el-table-column prop="field" label="字段名" min-width="130">
              <template #default="{ row }">
                <div class="flex items-center gap-1.5">
                  <span class="font-medium text-fg">{{ row.field }}</span>
                  <el-tag v-if="row.changed" type="warning" size="small" effect="light">
                    已变更
                  </el-tag>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="before" label="变更前 (Before)" min-width="170">
              <template #default="{ row }">
                <pre class="whitespace-pre-wrap break-all text-caption" :class="row.changed ? 'text-danger' : 'text-fg-secondary'">{{ row.before }}</pre>
              </template>
            </el-table-column>
            <el-table-column prop="after" label="变更后 (After)" min-width="170">
              <template #default="{ row }">
                <pre class="whitespace-pre-wrap break-all text-caption" :class="row.changed ? 'text-success font-medium' : 'text-fg-secondary'">{{ row.after }}</pre>
              </template>
            </el-table-column>
          </el-table>
          <div v-else class="rounded-lg border border-default bg-subtle p-4 text-center text-caption text-fg-muted">
            暂无字段变更对比数据
          </div>
        </section>

        <section v-if="activeDetail.extra">
          <h3 class="mb-3 text-subtitle font-semibold text-fg">扩展信息 (extra JSON)</h3>
          <pre class="app-scroll max-h-64 rounded-lg border border-default bg-subtle p-3 text-caption text-fg">{{
            safeFormatJson(activeDetail.extra)
          }}</pre>
        </section>
      </div>
    </el-drawer>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { operateLogApi, type OperateLogItem, type OperateLogQuery } from '@/api/logs'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime, safeFormatJson } from '@/utils/format'

defineOptions({ name: 'SystemOperateLog' })

interface DiffRow {
  field: string
  before: string
  after: string
  changed: boolean
}

const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<OperateLogItem> | null>(null)
const queryItems = ref<OperateLogQuery>({})
const datetimeRange = ref<[string, string] | null>(null)
const selectedIds = ref<number[]>([])
const exporting = ref(false)
const deletingBatch = ref(false)

const drawerVisible = ref(false)
const detailLoading = ref(false)
const activeDetail = ref<OperateLogItem | null>(null)

function formatDiffValue(val: unknown): string {
  if (val === undefined) return '-'
  if (val === null) return 'null'
  if (typeof val === 'object') {
    return JSON.stringify(val, null, 2)
  }
  return String(val)
}

const diffRows = computed<DiffRow[]>(() => {
  const extra = activeDetail.value?.extra
  if (!extra || typeof extra !== 'object') return []

  const beforeMap = extra.before && typeof extra.before === 'object' ? extra.before : {}
  const afterMap = extra.after && typeof extra.after === 'object' ? extra.after : {}
  const changesMap = extra.changes && typeof extra.changes === 'object' ? extra.changes : {}

  const keySet = new Set<string>([
    ...Object.keys(beforeMap),
    ...Object.keys(afterMap),
    ...Object.keys(changesMap),
  ])

  if (keySet.size > 0) {
    return Array.from(keySet)
      .sort()
      .map((field) => {
        const changeEntry = changesMap[field]
        const beforeRaw = changeEntry ? changeEntry.old : beforeMap[field]
        const afterRaw = changeEntry ? changeEntry.new : afterMap[field]
        const changed =
          Boolean(changeEntry) || JSON.stringify(beforeRaw) !== JSON.stringify(afterRaw)
        return {
          field,
          before: formatDiffValue(beforeRaw),
          after: formatDiffValue(afterRaw),
          changed,
        }
      })
  }

  if ('before_status' in extra || 'after_status' in extra) {
    return [
      {
        field: 'status',
        before: formatDiffValue(extra.before_status),
        after: formatDiffValue(extra.after_status),
        changed: extra.before_status !== extra.after_status,
      },
    ]
  }

  return []
})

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

function handleSelectionChange(rows: OperateLogItem[]): void {
  selectedIds.value = rows.map((item) => item.id)
}

async function openDetail(row: OperateLogItem): Promise<void> {
  activeDetail.value = row
  drawerVisible.value = true
  detailLoading.value = true
  try {
    const res = await operateLogApi.getById({ id: row.id })
    activeDetail.value = res.data
  } finally {
    detailLoading.value = false
  }
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    await operateLogApi.exportCsv({
      username: queryItems.value.username,
      type: queryItems.value.type,
      sub_type: queryItems.value.sub_type,
      success: queryItems.value.success,
      trace_id: queryItems.value.trace_id,
      start_time: queryItems.value.start_time,
      end_time: queryItems.value.end_time,
    })
    feedback.message.success('操作日志导出成功')
  } catch (err) {
    const message = err instanceof Error ? err.message : '服务器异常，请稍后重试'
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

async function handleDeleteSingle(id: number): Promise<void> {
  const res = await operateLogApi.delete({ id })
  feedback.message.success(res.msg || '删除成功')
  await tableRef.value?.reload()
}

async function handleBatchDelete(): Promise<void> {
  if (selectedIds.value.length === 0) return
  await feedback.confirm(`确定要删除选中的 ${selectedIds.value.length} 条操作日志吗？`)
  deletingBatch.value = true
  try {
    const res = await operateLogApi.delete({ ids: selectedIds.value })
    feedback.message.success(res.msg || '删除成功')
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
