<template>
  <CrudDialog
    v-model:visible="visible"
    :title="title || t('components.importDialog.title')"
    :loading="importing"
    width="640px"
    @save="handleSubmit"
  >
    <div class="space-y-4">
      <div class="flex items-center justify-between rounded-xl border border-default bg-subtle px-4 py-3">
        <p class="text-caption text-fg-secondary">
          {{ t('components.importDialog.uploadTip', { accept }) }}
        </p>
        <el-button
          v-if="templateUrl || downloadTemplate"
          type="primary"
          plain
          size="small"
          :loading="downloading"
          @click="handleDownloadTemplate"
        >
          <AppIcon icon="material-symbols:download" size="xs" class="mr-1" />
          {{ t('components.importDialog.downloadTemplate') }}
        </el-button>
      </div>

      <el-upload
        :file-list="fileList"
        action="#"
        drag
        :limit="1"
        :accept="accept"
        :auto-upload="false"
        :on-change="handleFileChange"
        :on-remove="handleFileRemove"
      >
        <div class="flex flex-col items-center justify-center gap-2 py-4">
          <AppIcon icon="material-symbols:upload-file-outline" size="xl" class="text-primary" />
          <p class="text-body text-fg-secondary">{{ t('components.importDialog.dragTip') }}</p>
        </div>
      </el-upload>

      <div v-if="importResult" class="space-y-3 rounded-xl border border-default bg-canvas p-4">
        <div class="text-body font-medium text-fg">{{ t('components.importDialog.resultSummary') }}</div>
        <div class="grid grid-cols-3 gap-3">
          <div
            v-for="stat in summaryCards"
            :key="stat.key"
            class="rounded-lg border border-default bg-surface px-3 py-2 text-center"
          >
            <div class="text-caption text-fg-muted">{{ t(stat.labelKey) }}</div>
            <div class="mt-1 text-title font-semibold" :class="stat.valueClass">{{ stat.value }}</div>
          </div>
        </div>

        <div v-if="importResult.errors.length > 0" class="space-y-2">
          <div class="text-caption font-medium text-danger">
            {{ t('components.importDialog.errorDetails') }}
          </div>
          <el-table :data="importResult.errors" border size="small" max-height="220" class="w-full">
            <el-table-column
              prop="row"
              :label="t('components.importDialog.rowNumber')"
              width="90"
              align="center"
            />
            <el-table-column
              prop="message"
              :label="t('components.importDialog.errorMessage')"
              min-width="260"
              show-overflow-tooltip
            />
          </el-table>
        </div>
      </div>
    </div>

    <template #footer>
      <el-button @click="visible = false">{{ t('common.close') }}</el-button>
      <el-button
        type="primary"
        :loading="importing"
        :disabled="!selectedFile"
        @click="handleSubmit"
      >
        {{ importing ? t('components.importDialog.importing') : t('components.importDialog.startImport') }}
      </el-button>
    </template>
  </CrudDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { UploadFile, UploadFiles, UploadUserFile } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { http } from '@/api/request'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import type { ApiResponse } from '@/types/api'
import type { ImportResult } from '@/types/common'
import { getToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'

const props = withDefaults(
  defineProps<{
    title?: string
    templateUrl?: string
    importUrl?: string
    templateFilename?: string
    accept?: string
    downloadTemplate?: () => Promise<Blob>
    uploadImport?: (file: File) => Promise<ApiResponse<ImportResult>>
  }>(),
  {
    title: '',
    templateUrl: '',
    importUrl: '',
    templateFilename: 'import_template.csv',
    accept: '.csv,.xlsx,.xls',
    downloadTemplate: undefined,
    uploadImport: undefined,
  },
)

const visible = defineModel<boolean>('visible', { default: false })

const emit = defineEmits<{
  success: [result: ImportResult]
}>()

const { t } = useI18n()
const downloading = ref(false)
const importing = ref(false)
const fileList = ref<UploadUserFile[]>([])
const selectedFile = ref<File | null>(null)
const importResult = ref<ImportResult | null>(null)

const summaryCards = computed(() => {
  if (!importResult.value) return []
  return [
    {
      key: 'total',
      labelKey: 'components.importDialog.totalCount',
      value: importResult.value.total,
      valueClass: 'text-fg',
    },
    {
      key: 'success',
      labelKey: 'components.importDialog.successCount',
      value: importResult.value.success_count,
      valueClass: 'text-success',
    },
    {
      key: 'fail',
      labelKey: 'components.importDialog.failCount',
      value: importResult.value.fail_count,
      valueClass: importResult.value.fail_count > 0 ? 'text-danger' : 'text-fg-muted',
    },
  ]
})

watch(visible, (open) => {
  if (open) {
    fileList.value = []
    selectedFile.value = null
    importResult.value = null
  }
})

function handleFileChange(uploadFile: UploadFile, uploadFiles: UploadFiles): void {
  fileList.value = uploadFiles
  selectedFile.value = uploadFile.raw ?? null
  importResult.value = null
}

function handleFileRemove(): void {
  fileList.value = []
  selectedFile.value = null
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

async function handleDownloadTemplate(): Promise<void> {
  downloading.value = true
  try {
    let blob: Blob
    if (props.downloadTemplate) {
      blob = await props.downloadTemplate()
    } else {
      const baseApi = (import.meta.env.VITE_BASE_API || '/api/v1').replace(/\/$/, '')
      const targetPath = props.templateUrl.startsWith('/') ? props.templateUrl : `/${props.templateUrl}`
      const token = getToken()
      const response = await fetch(`${baseApi}${targetPath}`, {
        headers: token ? { token } : {},
      })
      if (!response.ok) {
        throw new Error(t('components.importDialog.templateFailed'))
      }
      blob = await response.blob()
    }
    triggerBlobDownload(blob, props.templateFilename)
    feedback.message.success(t('components.importDialog.templateSuccess'))
  } catch (err) {
    const message = err instanceof Error ? err.message : t('components.importDialog.templateFailed')
    feedback.message.error(message)
  } finally {
    downloading.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (!selectedFile.value) {
    feedback.message.warning(t('components.importDialog.selectFileFirst'))
    return
  }

  importing.value = true
  try {
    let res: ApiResponse<ImportResult>
    if (props.uploadImport) {
      res = await props.uploadImport(selectedFile.value)
    } else {
      const formData = new FormData()
      formData.append('file', selectedFile.value)
      res = await http.post<ApiResponse<ImportResult>>(props.importUrl, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    }
    importResult.value = res.data
    feedback.message.success(
      res.msg ||
        t('components.importDialog.importSuccess', {
          success: res.data.success_count,
          fail: res.data.fail_count,
        }),
    )
    emit('success', res.data)
  } finally {
    importing.value = false
  }
}
</script>
