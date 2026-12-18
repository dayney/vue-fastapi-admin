<template>
  <PageContainer :title="t('views.file.title')">
    <template #action>
      <el-button
        v-permission="'system:file:upload'"
        type="primary"
        @click="openUploadDialog"
      >
        <AppIcon icon="material-symbols:cloud-upload-outline" size="sm" class="mr-1.5" />
        {{ t('views.file.uploadBtn') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="fileApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-52!"
          :placeholder="t('views.file.namePlaceholder')"
        />
        <el-input
          v-model="queryItems.mime_type"
          clearable
          class="w-48!"
          :placeholder="t('views.file.mimePlaceholder')"
        />
        <el-select
          v-model="queryItems.is_public"
          clearable
          class="w-36!"
          :placeholder="t('views.file.isPublicPlaceholder')"
        >
          <el-option :label="t('views.file.publicTag')" :value="true" />
          <el-option :label="t('views.file.privateTag')" :value="false" />
        </el-select>
      </template>

      <el-table-column :label="t('views.file.previewCol')" width="84" align="center">
        <template #default="{ row }">
          <img
            v-if="isImageMime(row.mime_type) && row.is_public"
            :src="row.url"
            :alt="row.name"
            class="mx-auto h-10 w-10 cursor-pointer rounded-lg border border-default bg-subtle object-cover"
            @click="handlePreviewImage(row as FileItem)"
          />
          <button
            v-else-if="isImageMime(row.mime_type)"
            type="button"
            class="inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-lg border border-default bg-subtle text-primary transition-colors hover:border-primary"
            @click="handlePreviewImage(row as FileItem)"
          >
            <AppIcon icon="material-symbols:image-outline" size="lg" />
          </button>
          <div
            v-else
            class="mx-auto inline-flex h-10 w-10 items-center justify-center rounded-lg border border-default bg-subtle text-fg-secondary"
          >
            <AppIcon :icon="resolveFileIcon(row.mime_type)" size="lg" />
          </div>
        </template>
      </el-table-column>

      <el-table-column prop="name" :label="t('views.file.nameCol')" min-width="200" show-overflow-tooltip />

      <el-table-column :label="t('views.file.sizeCol')" width="110" align="right">
        <template #default="{ row }">
          <span class="font-mono text-caption text-fg-secondary">{{ formatFileSize(row.size) }}</span>
        </template>
      </el-table-column>

      <el-table-column prop="mime_type" :label="t('views.file.mimeCol')" min-width="160" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg-secondary">{{ row.mime_type }}</code>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.file.sha256Col')" width="150" align="center">
        <template #default="{ row }">
          <el-tooltip :content="row.sha256" placement="top">
            <button
              type="button"
              class="cursor-pointer rounded bg-subtle px-1.5 py-0.5 font-mono text-caption text-primary transition-colors hover:bg-primary-soft"
              @click="handleCopySha(row.sha256)"
            >
              {{ formatShaShort(row.sha256) }}
            </button>
          </el-tooltip>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.file.accessCol')" width="95" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_public ? 'success' : 'info'" size="small">
            {{ row.is_public ? t('views.file.publicTag') : t('views.file.privateTag') }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.file.bizCol')" min-width="120" align="center" show-overflow-tooltip>
        <template #default="{ row }">
          <el-tag v-if="row.biz_type" type="primary" size="small" effect="plain">
            {{ formatBizLabel(row as FileItem) }}
          </el-tag>
          <span v-else class="text-fg-muted">-</span>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.file.createdAtCol')" width="175" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column :label="t('common.actions')" width="240" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="isImageMime(row.mime_type)"
            type="primary"
            link
            @click="handlePreviewImage(row as FileItem)"
          >
            {{ t('views.file.previewBtn') }}
          </el-button>
          <el-button
            v-if="hasPerm('system:file:download')"
            type="primary"
            link
            :loading="downloadingId === row.id"
            @click="handleDownload(row as FileItem)"
          >
            {{ t('views.file.downloadBtn') }}
          </el-button>
          <el-button
            v-if="row.is_public"
            type="primary"
            link
            @click="handleCopyPublicUrl(row as FileItem)"
          >
            {{ t('views.file.copyLinkBtn') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:file:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDeleteFile(row.id)"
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
      v-model:visible="uploadDialogVisible"
      :title="t('views.file.uploadDialogTitle')"
      :show-footer="false"
      width="560px"
    >
      <el-form label-width="100px" class="space-y-4">
        <el-form-item :label="t('views.file.uploadModeLabel')">
          <el-radio-group
            :model-value="uploadMode"
            @change="handleUploadModeChange"
          >
            <el-radio-button value="file">{{ t('views.file.uploadModeFile') }}</el-radio-button>
            <el-radio-button value="image">{{ t('views.file.uploadModeImage') }}</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item :label="t('views.file.uploadIsPublic')">
          <div class="flex items-center gap-3">
            <el-switch
              :model-value="uploadOptions.isPublic"
              @change="(val) => (uploadOptions.isPublic = Boolean(val))"
            />
            <span class="text-caption text-fg-secondary">{{ t('views.file.uploadIsPublicTip') }}</span>
          </div>
        </el-form-item>

        <el-form-item :label="t('views.file.uploadBizType')">
          <el-input
            v-model="uploadOptions.bizType"
            clearable
            :placeholder="t('views.file.uploadBizTypePlaceholder')"
          />
        </el-form-item>

        <div class="pt-2">
          <FileUpload
            v-if="uploadMode === 'file'"
            :key="`file-${uploadWidgetKey}`"
            v-model="uploadedFileValue"
            :biz-type="uploadOptions.bizType.trim()"
            :is-public="uploadOptions.isPublic"
            value-mode="id"
            @uploaded="handleUploaded"
          />
          <ImageUpload
            v-else
            :key="`image-${uploadWidgetKey}`"
            v-model="uploadedImageValue"
            :biz-type="uploadOptions.bizType.trim()"
            :is-public="uploadOptions.isPublic"
            value-mode="url"
            accept="image/jpeg,image/png,image/gif,image/webp,image/svg+xml"
            @uploaded="handleUploaded"
          />
        </div>
      </el-form>
    </CrudDialog>

    <el-dialog
      v-model="previewVisible"
      :title="t('views.file.previewDialogTitle', { name: previewName })"
      width="640px"
      align-center
      @closed="cleanupPreviewUrl"
    >
      <div v-loading="previewLoading" class="flex min-h-48 items-center justify-center">
        <img
          v-if="previewImageUrl"
          :src="previewImageUrl"
          :alt="previewName"
          class="max-h-96 rounded-lg object-contain"
        />
      </div>
    </el-dialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useClipboard } from '@vueuse/core'
import { ElLoading } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { fileApi, triggerBlobDownload, type FileItem, type FileQuery } from '@/api/file'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import FileUpload from '@/components/upload/FileUpload.vue'
import ImageUpload from '@/components/upload/ImageUpload.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'SystemFile' })

const vLoading = ElLoading.directive

const SIZE_UNITS = ['B', 'KB', 'MB', 'GB'] as const

const { t } = useI18n()
const { hasPerm } = usePermission()
const { copy } = useClipboard({ legacy: true })

const tableRef = ref<CrudTableExpose<FileItem> | null>(null)
const queryItems = ref<FileQuery>({})
const downloadingId = ref<number | null>(null)

const uploadDialogVisible = ref(false)
const uploadMode = ref<'file' | 'image'>('file')
const uploadWidgetKey = ref(0)
const uploadedFileValue = ref<string | number | null | undefined>(null)
const uploadedImageValue = ref<string | number | null | undefined>('')
const uploadOptions = reactive({
  isPublic: false,
  bizType: '',
})

const previewVisible = ref(false)
const previewLoading = ref(false)
const previewName = ref('')
const previewImageUrl = ref('')
let activeObjectUrl: string | null = null

function isImageMime(mime: string): boolean {
  return mime.startsWith('image/')
}

function resolveFileIcon(mime: string): string {
  if (mime.includes('pdf')) return 'material-symbols:picture-as-pdf-outline'
  if (mime.includes('zip') || mime.includes('compressed') || mime.includes('archive')) {
    return 'material-symbols:folder-zip-outline'
  }
  if (mime.includes('sheet') || mime.includes('excel') || mime.includes('csv')) {
    return 'material-symbols:table-chart-outline'
  }
  if (mime.startsWith('text/')) return 'material-symbols:description-outline'
  return 'material-symbols:draft-outline'
}

function formatFileSize(bytes: number): string {
  if (bytes <= 0) return '0 B'
  let value = bytes
  let unitIdx = 0
  while (value >= 1024 && unitIdx < SIZE_UNITS.length - 1) {
    value /= 1024
    unitIdx += 1
  }
  return unitIdx === 0 ? `${value} ${SIZE_UNITS[unitIdx]}` : `${value.toFixed(2)} ${SIZE_UNITS[unitIdx]}`
}

function formatShaShort(sha256: string): string {
  if (!sha256) return '-'
  return sha256.length > 12 ? `${sha256.slice(0, 12)}...` : sha256
}

function formatBizLabel(row: FileItem): string {
  if (!row.biz_type) return '-'
  return row.biz_id !== null ? `${row.biz_type}#${row.biz_id}` : row.biz_type
}

function resetUploadWidget(): void {
  uploadedFileValue.value = null
  uploadedImageValue.value = ''
  uploadWidgetKey.value += 1
}

function handleUploadModeChange(val: string | number | boolean | undefined): void {
  uploadMode.value = val === 'image' ? 'image' : 'file'
  resetUploadWidget()
}

function openUploadDialog(): void {
  resetUploadWidget()
  uploadDialogVisible.value = true
}

function handleUploaded(): void {
  void tableRef.value?.handleSearch()
}

function cleanupPreviewUrl(): void {
  if (activeObjectUrl) {
    URL.revokeObjectURL(activeObjectUrl)
    activeObjectUrl = null
  }
  previewImageUrl.value = ''
}

async function handlePreviewImage(row: FileItem): Promise<void> {
  cleanupPreviewUrl()
  previewName.value = row.name
  previewVisible.value = true

  if (row.is_public) {
    previewImageUrl.value = row.url
    return
  }

  previewLoading.value = true
  try {
    const blob = await fileApi.downloadBlob(row.id)
    activeObjectUrl = URL.createObjectURL(blob)
    previewImageUrl.value = activeObjectUrl
  } finally {
    previewLoading.value = false
  }
}

async function handleDownload(row: FileItem): Promise<void> {
  downloadingId.value = row.id
  try {
    const blob = await fileApi.downloadBlob(row.id)
    triggerBlobDownload(blob, row.name)
    feedback.message.success(t('views.file.downloadSuccess'))
  } finally {
    downloadingId.value = null
  }
}

async function handleCopyPublicUrl(row: FileItem): Promise<void> {
  const fullUrl = row.url.startsWith('http') ? row.url : `${window.location.origin}${row.url}`
  await copy(fullUrl)
  feedback.message.success(t('views.file.copyLinkSuccess'))
}

async function handleCopySha(sha256: string): Promise<void> {
  if (!sha256) return
  await copy(sha256)
  feedback.message.success(t('views.file.copyShaSuccess'))
}

async function handleDeleteFile(id: number): Promise<void> {
  const res = await fileApi.delete({ id })
  feedback.message.success(res.msg || t('common.deleteSuccess'))
  await tableRef.value?.handleSearch()
}

onBeforeUnmount(() => {
  cleanupPreviewUrl()
})

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
