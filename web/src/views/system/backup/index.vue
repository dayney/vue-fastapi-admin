<template>
  <PageContainer title="数据库备份">
    <template #action>
      <el-button
        v-permission="'system:backup:create'"
        type="primary"
        @click="openCreateDialog"
      >
        <AppIcon icon="carbon:data-backup" size="sm" class="mr-1.5" />
        立即备份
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
          placeholder="请输入备份文件名"
        />
        <el-select
          v-model="queryItems.trigger_type"
          clearable
          class="w-36!"
          placeholder="请选择触发方式"
        >
          <el-option
            v-for="opt in TRIGGER_OPTIONS"
            :key="opt.value"
            :label="opt.labelKey"
            :value="opt.value"
          />
        </el-select>
        <DictSelect
          v-model="queryItems.status"
          dict-type="infra_backup_status"
          value-type="number"
          class="w-36!"
          placeholder="请选择状态"
        />
      </template>

      <el-table-column prop="filename" label="文件名" min-width="230" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg">{{ row.filename }}</code>
        </template>
      </el-table-column>

      <el-table-column label="包含上传文件" width="120" align="center">
        <template #default="{ row }">
          <el-tag :type="row.include_uploads ? 'primary' : 'info'" size="small">
            {{ row.include_uploads ? '是' : '否' }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="触发方式" width="110" align="center">
        <template #default="{ row }">
          <el-tag :type="row.trigger_type === 'schedule' ? 'warning' : 'primary'" size="small" effect="light">
            {{
              row.trigger_type === 'schedule'
                ? '定时备份'
                : '手动备份'
            }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="文件大小" width="115" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">{{ formatFileSize(row.file_size) }}</span>
        </template>
      </el-table-column>

      <el-table-column label="耗时" width="100" align="center">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{ `${row.duration_ms ?? 0} ms` }}
          </span>
        </template>
      </el-table-column>

      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <DictTag dict-type="infra_backup_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column prop="error_msg" label="错误信息" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <span v-if="row.error_msg" class="text-caption text-danger">{{ row.error_msg }}</span>
          <span v-else class="text-caption text-fg-muted">-</span>
        </template>
      </el-table-column>

      <el-table-column label="创建时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column label="操作" width="230" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:backup:download')"
            type="primary"
            link
            :disabled="row.status !== 1"
            @click="openDownloadDialog(row as BackupItem)"
          >
            下载备份
          </el-button>
          <el-button
            type="info"
            link
            :loading="guideLoadingId === row.id"
            :disabled="row.status !== 1"
            @click="openRestoreGuide(row as BackupItem)"
          >
            恢复指引
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:backup:delete')"
            title="确定删除该记录吗？"
            @confirm="handleDeleteBackup(row.id)"
          >
            <template #reference>
              <el-button type="danger" link :loading="deletingId === row.id">
                删除
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <!-- 立即备份选项弹窗 -->
    <CrudDialog
      v-model:visible="createVisible"
      title="立即执行数据库备份"
      :loading="creating"
      width="500px"
    >
      <div class="space-y-4">
        <el-alert
          title="立即备份将执行 pg_dump，期间请勿重复触发高负载任务。"
          type="info"
          :closable="false"
          show-icon
        />

        <el-form label-width="120px">
          <el-form-item label="包含上传文件">
            <el-switch
              :model-value="createForm.include_uploads"
              @change="(val) => (createForm.include_uploads = Boolean(val))"
            />
          </el-form-item>
        </el-form>

        <p class="rounded-lg border border-border-subtle bg-subtle p-3 text-caption text-fg-secondary">
          开启后将通过 tar.gz 同步打包上传目录（STORAGE_DIR），文件体积与备份耗时将有所增加。
        </p>
      </div>

      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreateBackup">
          开始备份
        </el-button>
      </template>
    </CrudDialog>

    <!-- 下载备份二次密码验证弹窗 -->
    <CrudDialog
      v-model:visible="downloadVisible"
      title="二次密码验证"
      :loading="downloading"
      width="460px"
    >
      <div class="space-y-4">
        <p class="text-body text-fg-secondary">
          数据库备份包含完整业务数据，仅超级管理员可下载。请输入当前登录密码进行身份核验：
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
          <el-form-item label="登录密码" prop="password">
            <el-input
              v-model="downloadForm.password"
              type="password"
              show-password
              clearable
              placeholder="请输入当前登录密码"
              @keydown.enter.prevent="handleConfirmDownload"
            />
          </el-form-item>
        </el-form>
      </div>

      <template #footer>
        <el-button @click="downloadVisible = false">取消</el-button>
        <el-button type="primary" :loading="downloading" @click="handleConfirmDownload">
          验证并下载
        </el-button>
      </template>
    </CrudDialog>

    <!-- 恢复指引只读弹窗 -->
    <CrudDialog
      v-model:visible="guideVisible"
      title="数据库恢复指引（只读命令）"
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
            备份与目标库信息
          </h3>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="备份文件">
              {{ restoreGuide.filename }}
            </el-descriptions-item>
            <el-descriptions-item label="数据库地址">
              {{ `${restoreGuide.host}:${restoreGuide.port}` }}
            </el-descriptions-item>
            <el-descriptions-item label="数据库用户">
              {{ restoreGuide.username }}
            </el-descriptions-item>
            <el-descriptions-item label="目标数据库">
              {{ restoreGuide.database }}
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <div class="space-y-2">
          <h3 class="text-body font-semibold text-fg">
            标准恢复步骤命令
          </h3>
          <div
            v-for="(cmd, idx) in restoreGuide.commands"
            :key="cmd"
            class="rounded-lg border border-default bg-subtle p-3"
          >
            <div class="mb-1.5 flex items-center justify-between">
              <span class="text-caption font-medium text-fg-secondary">
                {{ `步骤 ${idx + 1}` }}
              </span>
              <el-button type="primary" link size="small" @click="copyCommand(cmd)">
                <AppIcon icon="material-symbols:content-copy-outline" size="xs" class="mr-1" />
                复制
              </el-button>
            </div>
            <pre class="app-scroll text-caption text-fg whitespace-pre-wrap break-all">{{ cmd }}</pre>
          </div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <h3 class="text-body font-semibold text-fg">
              安全演练：恢复至新建测试库（推荐先验证）
            </h3>
            <el-button
              type="primary"
              link
              size="small"
              @click="copyCommand(restoreGuide.restore_to_new_db_command)"
            >
              <AppIcon icon="material-symbols:content-copy-outline" size="xs" class="mr-1" />
              复制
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
  { value: 'manual', labelKey: '手动备份' },
  { value: 'schedule', labelKey: '定时备份' },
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
  password: [{ required: true, message: '请输入当前登录密码', trigger: 'blur' }],
}))

function openCreateDialog(): void {
  createForm.value = { include_uploads: false }
  createVisible.value = true
}

async function handleCreateBackup(): Promise<void> {
  creating.value = true
  try {
    const res = await backupApi.create({ include_uploads: createForm.value.include_uploads })
    feedback.message.success(res.msg || '数据库备份成功')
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
    feedback.message.success('备份文件已开始下载')
    downloadVisible.value = false
  } catch (err) {
    const message = err instanceof Error ? err.message : '服务器异常，请稍后重试'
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
  feedback.message.success('复制成功')
}

async function handleDeleteBackup(id: number): Promise<void> {
  deletingId.value = id
  try {
    const res = await backupApi.delete({ id })
    feedback.message.success(res.msg || '删除成功')
    await tableRef.value?.reload()
  } finally {
    deletingId.value = null
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
