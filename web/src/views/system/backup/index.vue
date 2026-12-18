<template>
  <PageContainer :title="t('views.backup.title')">
    <template #action>
      <el-button
        v-permission="'system:backup:create'"
        type="primary"
        @click="openCreateDialog"
      >
        <AppIcon icon="carbon:data-backup" size="sm" class="mr-1.5" />
        {{ t('views.backup.createBackup') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="backupApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.filename"
          clearable
          class="w-52!"
          :placeholder="t('views.backup.filenamePlaceholder')"
        />
        <el-select
          v-model="queryItems.trigger_type"
          clearable
          class="w-36!"
          :placeholder="t('views.backup.triggerTypePlaceholder')"
        >
          <el-option
            v-for="opt in TRIGGER_OPTIONS"
            :key="opt.value"
            :label="t(opt.labelKey)"
            :value="opt.value"
          />
        </el-select>
        <DictSelect
          v-model="queryItems.status"
          dict-type="infra_backup_status"
          value-type="number"
          class="w-36!"
          :placeholder="t('views.backup.statusPlaceholder')"
        />
      </template>

      <el-table-column prop="filename" :label="t('views.backup.filename')" min-width="230" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg">{{ row.filename }}</code>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.includeUploads')" width="120" align="center">
        <template #default="{ row }">
          <el-tag :type="row.include_uploads ? 'primary' : 'info'" size="small">
            {{ row.include_uploads ? t('common.yes') : t('common.no') }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.triggerType')" width="110" align="center">
        <template #default="{ row }">
          <el-tag :type="row.trigger_type === 'schedule' ? 'warning' : 'primary'" size="small" effect="light">
            {{
              row.trigger_type === 'schedule'
                ? t('views.backup.triggerSchedule')
                : t('views.backup.triggerManual')
            }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.fileSize')" width="115" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">{{ formatFileSize(row.file_size) }}</span>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.duration')" width="100" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{ t('views.backup.durationMs', { ms: row.duration_ms ?? 0 }) }}
          </span>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.status')" width="100" align="center">
        <template #default="{ row }">
          <DictTag dict-type="infra_backup_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column prop="error_msg" :label="t('views.backup.errorMsg')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <span v-if="row.error_msg" class="text-caption text-danger">{{ row.error_msg }}</span>
          <span v-else class="text-caption text-fg-muted">-</span>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.backup.createdAt')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column :label="t('common.actions')" width="230" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:backup:download')"
            type="primary"
            link
            :disabled="row.status !== 1"
            @click="openDownloadDialog(row as BackupItem)"
          >
            {{ t('views.backup.download') }}
          </el-button>
          <el-button
            type="info"
            link
            :loading="guideLoadingId === row.id"
            :disabled="row.status !== 1"
            @click="openRestoreGuide(row as BackupItem)"
          >
            {{ t('views.backup.restoreGuide') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:backup:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDeleteBackup(row.id)"
          >
            <template #reference>
              <el-button type="danger" link :loading="deletingId === row.id">
                {{ t('common.delete') }}
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <!-- 立即备份选项弹窗 -->
    <CrudDialog
      v-model:visible="createVisible"
      :title="t('views.backup.createDialogTitle')"
      :loading="creating"
      width="500px"
    >
      <div class="space-y-4">
        <el-alert
          :title="t('views.backup.backupWarningTip')"
          type="info"
          :closable="false"
          show-icon
        />

        <el-form label-width="120px">
          <el-form-item :label="t('views.backup.includeUploads')">
            <el-switch
              :model-value="createForm.include_uploads"
              @change="(val) => (createForm.include_uploads = Boolean(val))"
            />
          </el-form-item>
        </el-form>

        <p class="rounded-lg border border-border-subtle bg-subtle p-3 text-caption text-fg-secondary">
          {{ t('views.backup.includeUploadsTip') }}
        </p>
      </div>

      <template #footer>
        <el-button @click="createVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreateBackup">
          {{ t('views.backup.startBackup') }}
        </el-button>
      </template>
    </CrudDialog>

    <!-- 下载备份二次密码验证弹窗 -->
    <CrudDialog
      v-model:visible="downloadVisible"
      :title="t('views.backup.downloadTitle')"
      :loading="downloading"
      width="460px"
    >
      <div class="space-y-4">
        <p class="text-body text-fg-secondary">
          {{ t('views.backup.downloadTip') }}
        </p>

        <div v-if="downloadTarget" class="rounded-lg border border-border-subtle bg-subtle px-3 py-2 text-caption text-fg">
          {{ downloadTarget.filename }}
        </div>

        <el-form
          ref="downloadFormRef"
          :model="downloadForm"
          :rules="downloadRules"
          label-width="95px"
        >
          <el-form-item :label="t('views.backup.confirmPassword')" prop="password">
            <el-input
              v-model="downloadForm.password"
              type="password"
              show-password
              clearable
              :placeholder="t('views.backup.confirmPasswordPlaceholder')"
              @keydown.enter.prevent="handleConfirmDownload"
            />
          </el-form-item>
        </el-form>
      </div>

      <template #footer>
        <el-button @click="downloadVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="downloading" @click="handleConfirmDownload">
          {{ t('views.backup.confirmDownload') }}
        </el-button>
      </template>
    </CrudDialog>

    <!-- 恢复指引只读弹窗 -->
    <CrudDialog
      v-model:visible="guideVisible"
      :title="t('views.backup.restoreGuideTitle')"
      :show-footer="false"
      width="740px"
    >
      <div v-if="restoreGuide" class="space-y-4">
        <el-alert
          :title="restoreGuide.warning"
          type="warning"
          :closable="false"
          show-icon
        />

        <div>
          <h3 class="mb-2 text-body font-semibold text-fg">
            {{ t('views.backup.restoreMetaTitle') }}
          </h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item :label="t('views.backup.restoreFilename')">
              {{ restoreGuide.filename }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.backup.restoreHostPort')">
              {{ `${restoreGuide.host}:${restoreGuide.port}` }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.backup.restoreUsername')">
              {{ restoreGuide.username }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('views.backup.restoreDatabase')">
              {{ restoreGuide.database }}
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <div class="space-y-2">
          <h3 class="text-body font-semibold text-fg">
            {{ t('views.backup.restoreCommandsTitle') }}
          </h3>
          <div
            v-for="(cmd, idx) in restoreGuide.commands"
            :key="cmd"
            class="rounded-lg border border-default bg-subtle p-3"
          >
            <div class="mb-1.5 flex items-center justify-between">
              <span class="text-caption font-medium text-fg-secondary">
                {{ t('views.backup.restoreStepLabel', { step: idx + 1 }) }}
              </span>
              <el-button type="primary" link size="small" @click="copyCommand(cmd)">
                <AppIcon icon="material-symbols:content-copy-outline" size="xs" class="mr-1" />
                {{ t('common.copy') }}
              </el-button>
            </div>
            <pre class="app-scroll text-caption text-fg whitespace-pre-wrap break-all">{{ cmd }}</pre>
          </div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <h3 class="text-body font-semibold text-fg">
              {{ t('views.backup.restoreNewDbTitle') }}
            </h3>
            <el-button
              type="primary"
              link
              size="small"
              @click="copyCommand(restoreGuide.restore_to_new_db_command)"
            >
              <AppIcon icon="material-symbols:content-copy-outline" size="xs" class="mr-1" />
              {{ t('common.copy') }}
            </el-button>
          </div>
          <pre class="app-scroll rounded-lg border border-default bg-subtle p-3 text-caption text-fg whitespace-pre-wrap break-all">{{
            restoreGuide.restore_to_new_db_command
          }}</pre>
        </div>
      </div>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  ElAlert,
  ElDescriptions,
  ElDescriptionsItem,
  type FormInstance,
  type FormRules,
} from 'element-plus'
import 'element-plus/es/components/alert/style/css'
import 'element-plus/es/components/descriptions/style/css'
import 'element-plus/es/components/descriptions-item/style/css'
import { useI18n } from 'vue-i18n'
import {
  backupApi,
  type BackupItem,
  type BackupQuery,
  type BackupRestoreGuide,
} from '@/api/backup'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '数据库备份' })

const TRIGGER_OPTIONS: ReadonlyArray<{ value: 'manual' | 'schedule'; labelKey: string }> = [
  { value: 'manual', labelKey: 'views.backup.triggerManual' },
  { value: 'schedule', labelKey: 'views.backup.triggerSchedule' },
]

function formatFileSize(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let idx = 0
  let size = bytes
  while (size >= 1024 && idx < units.length - 1) {
    size /= 1024
    idx += 1
  }
  return `${idx === 0 ? size : size.toFixed(2)} ${units[idx]}`
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<BackupItem> | null>(null)
const queryItems = ref<BackupQuery>({})

const createVisible = ref(false)
const creating = ref(false)
const createForm = ref({ include_uploads: false })

const downloadVisible = ref(false)
const downloading = ref(false)
const downloadTarget = ref<BackupItem | null>(null)
const downloadFormRef = ref<FormInstance | null>(null)
const downloadForm = ref({ password: '' })

const guideVisible = ref(false)
const guideLoadingId = ref<number | null>(null)
const restoreGuide = ref<BackupRestoreGuide | null>(null)
const deletingId = ref<number | null>(null)

const downloadRules = computed<FormRules>(() => ({
  password: [{ required: true, message: t('views.backup.confirmPasswordRequired'), trigger: 'blur' }],
}))

function openCreateDialog(): void {
  createForm.value = { include_uploads: false }
  createVisible.value = true
}

async function handleCreateBackup(): Promise<void> {
  creating.value = true
  try {
    const res = await backupApi.create({ include_uploads: createForm.value.include_uploads })
    feedback.message.success(res.msg || t('views.backup.backupSuccess'))
    createVisible.value = false
    await tableRef.value?.handleSearch()
  } finally {
    creating.value = false
  }
}

function openDownloadDialog(row: BackupItem): void {
  downloadTarget.value = row
  downloadForm.value = { password: '' }
  downloadVisible.value = true
}

async function handleConfirmDownload(): Promise<void> {
  if (!downloadTarget.value) return
  const valid = await downloadFormRef.value
    ?.validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  downloading.value = true
  try {
    const { blob, filename } = await backupApi.download(
      downloadTarget.value.id,
      downloadForm.value.password,
      downloadTarget.value.filename,
    )
    triggerBlobDownload(blob, filename)
    feedback.message.success(t('views.backup.downloadSuccess'))
    downloadVisible.value = false
  } catch (err) {
    const message = err instanceof Error ? err.message : t('http.serverError')
    feedback.message.error(message)
  } finally {
    downloading.value = false
  }
}

async function openRestoreGuide(row: BackupItem): Promise<void> {
  guideLoadingId.value = row.id
  try {
    const res = await backupApi.getRestoreGuide(row.id)
    restoreGuide.value = res.data
    guideVisible.value = true
  } finally {
    guideLoadingId.value = null
  }
}

async function copyCommand(command: string): Promise<void> {
  await navigator.clipboard.writeText(command)
  feedback.message.success(t('common.copySuccess'))
}

async function handleDeleteBackup(id: number): Promise<void> {
  deletingId.value = id
  try {
    const res = await backupApi.delete({ id })
    feedback.message.success(res.msg || t('common.deleteSuccess'))
    await tableRef.value?.reload()
  } finally {
    deletingId.value = null
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
