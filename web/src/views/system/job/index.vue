<template>
  <PageContainer :title="t('views.job.title')">
    <template #action>
      <el-button @click="openAllLogs">
        <AppIcon icon="carbon:catalog" size="sm" class="mr-1.5" />
        {{ t('views.job.allLogs') }}
      </el-button>
      <el-button
        v-permission="'system:job:create'"
        type="primary"
        @click="handleOpenAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.job.createJob') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="jobApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-48!"
          :placeholder="t('views.job.namePlaceholder')"
        />
        <el-select
          v-model="queryItems.handler_name"
          clearable
          filterable
          class="w-52!"
          :placeholder="t('views.job.handlerPlaceholder')"
        >
          <el-option
            v-for="handler in handlerOptions"
            :key="handler.name"
            :label="`${handler.label} (${handler.name})`"
            :value="handler.name"
          />
        </el-select>
        <el-select
          v-model="queryItems.status"
          clearable
          class="w-32!"
          :placeholder="t('views.job.statusPlaceholder')"
        >
          <el-option
            v-for="opt in JOB_STATUS_OPTIONS"
            :key="opt.value"
            :label="t(opt.labelKey)"
            :value="opt.value"
          />
        </el-select>
      </template>

      <el-table-column prop="name" :label="t('views.job.name')" min-width="160" show-overflow-tooltip />

      <el-table-column :label="t('views.job.handlerName')" min-width="190">
        <template #default="{ row }">
          <div class="flex flex-col gap-0.5">
            <span class="text-body font-medium text-fg">
              {{ handlerMap[row.handler_name]?.label || row.handler_name }}
            </span>
            <code class="w-fit rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">
              {{ row.handler_name }}
            </code>
          </div>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.job.cronExpression')" min-width="135" align="center">
        <template #default="{ row }">
          <code class="rounded bg-subtle px-2 py-0.5 text-caption text-fg">{{ row.cron_expression }}</code>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.job.status')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="infra_job_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column prop="next_run_time" :label="t('views.job.nextRunTime')" min-width="165" align="center" />

      <el-table-column :label="t('views.job.retryConfig')" min-width="210" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{
              t('views.job.retryConfigDisplay', {
                count: row.retry_count,
                interval: row.retry_interval,
                timeout: row.monitor_timeout,
              })
            }}
          </span>
        </template>
      </el-table-column>

      <el-table-column prop="remark" :label="t('views.job.remark')" min-width="160" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>

      <el-table-column :label="t('common.actions')" width="280" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:job:update')"
            :type="row.status === 0 ? 'warning' : 'success'"
            link
            :loading="togglingId === row.id"
            @click="handleToggleStatus(row as JobItem)"
          >
            {{ row.status === 0 ? t('views.job.pause') : t('views.job.enable') }}
          </el-button>
          <el-button
            v-if="hasPerm('system:job:run')"
            type="success"
            link
            :loading="runningId === row.id"
            @click="handleRunNow(row as JobItem)"
          >
            {{ t('views.job.runNow') }}
          </el-button>
          <el-button type="info" link @click="openJobLogs(row as JobItem)">
            {{ t('views.job.logs') }}
          </el-button>
          <el-button
            v-if="hasPerm('system:job:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as JobItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:job:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDelete({ id: row.id })"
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

    <CrudDialog
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      width="640px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="125px"
      >
        <el-form-item :label="t('views.job.name')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.job.namePlaceholder')" />
        </el-form-item>

        <el-form-item :label="t('views.job.handlerName')" prop="handler_name">
          <el-select
            v-model="modalForm.handler_name"
            filterable
            :placeholder="t('views.job.handlerPlaceholder')"
            class="w-full"
          >
            <el-option
              v-for="handler in handlerOptions"
              :key="handler.name"
              :label="`${handler.label} (${handler.name})`"
              :value="handler.name"
            />
          </el-select>
          <p v-if="selectedHandler?.description" class="mt-1 text-caption text-fg-secondary">
            {{ selectedHandler.description }}
          </p>
        </el-form-item>

        <el-form-item :label="t('views.job.cronExpression')" prop="cron_expression">
          <el-input
            v-model="modalForm.cron_expression"
            clearable
            :placeholder="t('views.job.cronPlaceholder')"
          />
          <div class="mt-1.5 flex flex-wrap items-center gap-1.5">
            <span class="text-caption text-fg-muted">{{ t('views.job.cronPresetLabel') }}</span>
            <el-button
              v-for="preset in CRON_PRESETS"
              :key="preset.value"
              size="small"
              plain
              @click="modalForm.cron_expression = preset.value"
            >
              {{ t(preset.labelKey) }} ({{ preset.value }})
            </el-button>
          </div>
        </el-form-item>

        <el-form-item :label="t('views.job.handlerParam')" prop="handler_param_text">
          <el-input
            v-model="modalForm.handler_param_text"
            type="textarea"
            :rows="4"
            :placeholder="t('views.job.handlerParamPlaceholder')"
          />
        </el-form-item>

        <el-form-item :label="t('views.job.status')" prop="status">
          <el-radio-group
            :model-value="modalForm.status"
            @change="(val) => (modalForm.status = Number(val))"
          >
            <el-radio
              v-for="opt in JOB_STATUS_OPTIONS"
              :key="opt.value"
              :value="opt.value"
            >
              {{ t(opt.labelKey) }}
            </el-radio>
          </el-radio-group>
        </el-form-item>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-3">
          <el-form-item :label="t('views.job.retryCount')" prop="retry_count">
            <el-input-number
              :model-value="modalForm.retry_count"
              :min="0"
              :max="10"
              class="w-full!"
              @change="(val: number | undefined) => (modalForm.retry_count = val ?? 0)"
            />
          </el-form-item>
          <el-form-item :label="t('views.job.retryInterval')" prop="retry_interval">
            <el-input-number
              :model-value="modalForm.retry_interval"
              :min="0"
              :max="3600"
              class="w-full!"
              @change="(val: number | undefined) => (modalForm.retry_interval = val ?? 0)"
            />
          </el-form-item>
          <el-form-item :label="t('views.job.monitorTimeout')" prop="monitor_timeout">
            <el-input-number
              :model-value="modalForm.monitor_timeout"
              :min="0"
              :max="86400"
              class="w-full!"
              @change="(val: number | undefined) => (modalForm.monitor_timeout = val ?? 0)"
            />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.job.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            :placeholder="t('views.job.remarkPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>

    <JobLogsDrawer v-model:visible="logsDrawerVisible" :job="activeLogJob" />
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import {
  jobApi,
  type JobHandlerOption,
  type JobItem,
  type JobQuery,
} from '@/api/job'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import JobLogsDrawer from './components/JobLogsDrawer.vue'

defineOptions({ name: '定时任务' })

interface JobFormModel {
  id?: number
  name: string
  handler_name: string
  handler_param_text: string
  cron_expression: string
  status: number
  retry_count: number
  retry_interval: number
  monitor_timeout: number
  remark: string
}

const JOB_STATUS_OPTIONS: ReadonlyArray<{ value: number; labelKey: string }> = [
  { value: 0, labelKey: 'views.job.statusNormal' },
  { value: 1, labelKey: 'views.job.statusPaused' },
]

const CRON_PRESETS: ReadonlyArray<{ labelKey: string; value: string }> = [
  { labelKey: 'views.job.cronPresetEvery30Min', value: '*/30 * * * *' },
  { labelKey: 'views.job.cronPresetHourly', value: '0 * * * *' },
  { labelKey: 'views.job.cronPresetDaily2AM', value: '0 2 * * *' },
  { labelKey: 'views.job.cronPresetWeeklySun4AM', value: '0 4 * * 0' },
]

function parseHandlerParamObject(raw: string): Record<string, unknown> {
  const trimmed = raw.trim()
  if (!trimmed) return {}
  const parsed: unknown = JSON.parse(trimmed)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('Handler param must be a plain JSON object')
  }
  return parsed as Record<string, unknown>
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<JobItem> | null>(null)
const queryItems = ref<JobQuery>({})
const handlerOptions = ref<JobHandlerOption[]>([])
const togglingId = ref<number | null>(null)
const runningId = ref<number | null>(null)
const logsDrawerVisible = ref(false)
const activeLogJob = ref<JobItem | null>(null)

const handlerMap = computed<Record<string, JobHandlerOption>>(() => {
  const map: Record<string, JobHandlerOption> = {}
  for (const item of handlerOptions.value) {
    map[item.name] = item
  }
  return map
})

const {
  modalVisible,
  modalTitle,
  modalLoading,
  modalForm,
  bindModalFormRef,
  handleAdd,
  handleEdit,
  handleSave,
  handleDelete,
} = useCrud<JobFormModel, JobFormModel, JobFormModel, { id: number }>({
  name: () => t('views.job.entityName'),
  initForm: () => ({
    name: '',
    handler_name: '',
    handler_param_text: '{}',
    cron_expression: '0 2 * * *',
    status: 0,
    retry_count: 0,
    retry_interval: 0,
    monitor_timeout: 0,
    remark: '',
  }),
  doCreate: (form) =>
    jobApi.create({
      name: form.name.trim(),
      handler_name: form.handler_name,
      handler_param: parseHandlerParamObject(form.handler_param_text),
      cron_expression: form.cron_expression.trim(),
      status: form.status,
      retry_count: form.retry_count,
      retry_interval: form.retry_interval,
      monitor_timeout: form.monitor_timeout,
      remark: form.remark.trim() || null,
    }),
  doUpdate: (form) =>
    jobApi.update({
      id: form.id!,
      name: form.name.trim(),
      handler_name: form.handler_name,
      handler_param: parseHandlerParamObject(form.handler_param_text),
      cron_expression: form.cron_expression.trim(),
      status: form.status,
      retry_count: form.retry_count,
      retry_interval: form.retry_interval,
      monitor_timeout: form.monitor_timeout,
      remark: form.remark.trim() || null,
    }),
  doDelete: jobApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const selectedHandler = computed(() => handlerMap.value[modalForm.value.handler_name])

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.job.nameRequired'), trigger: 'blur' }],
  handler_name: [{ required: true, message: t('views.job.handlerRequired'), trigger: 'change' }],
  cron_expression: [{ required: true, message: t('views.job.cronRequired'), trigger: 'blur' }],
  handler_param_text: [
    {
      validator: (_rule, value: string, callback) => {
        try {
          parseHandlerParamObject(value || '{}')
          callback()
        } catch {
          callback(new Error(t('views.job.handlerParamInvalid')))
        }
      },
      trigger: 'blur',
    },
  ],
}))

async function loadHandlers(): Promise<void> {
  const res = await jobApi.getHandlers()
  handlerOptions.value = res.data
}

function handleOpenAdd(): void {
  handleAdd({
    handler_name: handlerOptions.value[0]?.name ?? '',
  })
}

function handleOpenEdit(row: JobItem): void {
  handleEdit({
    id: row.id,
    name: row.name,
    handler_name: row.handler_name,
    handler_param_text: JSON.stringify(row.handler_param ?? {}, null, 2),
    cron_expression: row.cron_expression,
    status: row.status,
    retry_count: row.retry_count,
    retry_interval: row.retry_interval,
    monitor_timeout: row.monitor_timeout,
    remark: row.remark ?? '',
  })
}

async function handleToggleStatus(row: JobItem): Promise<void> {
  const actionLabel = row.status === 0 ? t('views.job.pause') : t('views.job.enable')
  await feedback.confirm(t('views.job.toggleConfirm', { action: actionLabel, name: row.name }))
  togglingId.value = row.id
  try {
    const res = await jobApi.toggleStatus({ id: row.id })
    feedback.message.success(res.msg || t('views.job.toggleSuccess'))
    await tableRef.value?.reload()
  } finally {
    togglingId.value = null
  }
}

async function handleRunNow(row: JobItem): Promise<void> {
  await feedback.confirm(t('views.job.runConfirm', { name: row.name }))
  runningId.value = row.id
  try {
    const res = await jobApi.run({ id: row.id })
    feedback.message.success(res.msg || t('views.job.runSuccess'))
  } finally {
    runningId.value = null
  }
}

function openJobLogs(row: JobItem): void {
  activeLogJob.value = row
  logsDrawerVisible.value = true
}

function openAllLogs(): void {
  activeLogJob.value = null
  logsDrawerVisible.value = true
}

onMounted(() => {
  void loadHandlers()
  void tableRef.value?.handleSearch()
})
</script>
