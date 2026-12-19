<template>
  <PageContainer title="文件管理">
    <template #action>
      <el-button
        v-permission="'system:file:upload'"
        type="primary"
        @click="openUploadDialog"
      >
        <AppIcon icon="material-symbols:cloud-upload-outline" size="sm" class="mr-1.5" />
        上传文件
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
          placeholder="搜索文件名称"
        />
        <el-input
          v-model="queryItems.mime_type"
          clearable
          class="w-48!"
          placeholder="筛选 MIME 类型，如 image/"
        />
        <el-select
          v-model="queryItems.is_public"
          clearable
          class="w-36!"
          placeholder="访问权限"
        >
          <el-option label="公开" :value="true" />
          <el-option label="私有" :value="false" />
        </el-select>
      </template>

      <el-table-column label="预览" width="84" align="center">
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

      <el-table-column prop="name" label="文件名称" min-width="200" show-overflow-tooltip />

      <el-table-column label="文件大小" width="110" align="right">
        <template #default="{ row }">
          <span class="font-mono text-caption text-fg-secondary">{{ formatFileSize(row.size) }}</span>
        </template>
      </el-table-column>

      <el-table-column prop="mime_type" label="MIME 类型" min-width="160" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg-secondary">{{ row.mime_type }}</code>
        </template>
      </el-table-column>

      <el-table-column label="SHA256 摘要" width="150" align="center">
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

      <el-table-column label="访问权限" width="95" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_public ? 'success' : 'info'" size="small">
            {{ row.is_public ? '公开' : '私有' }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="业务归属" min-width="120" align="center" show-overflow-tooltip>
        <template #default="{ row }">
          <el-tag v-if="row.biz_type" type="primary" size="small" effect="plain">
            {{ formatBizLabel(row as FileItem) }}
          </el-tag>
          <span v-else class="text-fg-muted">-</span>
        </template>
      </el-table-column>

      <el-table-column label="上传时间" width="175" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column label="操作" width="240" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="isImageMime(row.mime_type)"
            type="primary"
            link
            @click="handlePreviewImage(row as FileItem)"
          >
            预览
          </el-button>
          <el-button
            v-if="hasPerm('system:file:download')"
            type="primary"
            link
            :loading="downloadingId === row.id"
            @click="handleDownload(row as FileItem)"
          >
            下载
          </el-button>
          <el-button
            v-if="row.is_public"
            type="primary"
            link
            @click="handleCopyPublicUrl(row as FileItem)"
          >
            复制链接
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:file:delete')"
            title="确定删除该记录吗？"
            @confirm="handleDeleteFile(row.id)"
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

    <CrudDialog
      v-model:visible="uploadDialogVisible"
      title="上传本地文件"
      :show-footer="false"
      width="560px"
    >
      <el-form label-width="100px" class="space-y-4">
        <el-form-item label="上传模式">
          <el-radio-group
            :model-value="uploadMode"
            @change="handleUploadModeChange"
          >
            <el-radio-button value="file">通用文件</el-radio-button>
            <el-radio-button value="image">图片文件</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="公开访问">
          <div class="flex items-center gap-3">
            <el-switch
              :model-value="uploadOptions.isPublic"
              @change="(val) => (uploadOptions.isPublic = Boolean(val))"
            />
            <span class="text-caption text-fg-secondary">开启后可通过免鉴权公开链接直接访问</span>
          </div>
        </el-form-item>

        <el-form-item label="业务归属">
          <el-input
            v-model="uploadOptions.bizType"
            clearable
            placeholder="可选，如 site / notice / common"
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
      :title="`图片预览 — ${previewName}`"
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
    feedback.message.success('文件下载已开始')
  } finally {
    downloadingId.value = null
  }
}

async function handleCopyPublicUrl(row: FileItem): Promise<void> {
  const fullUrl = row.url.startsWith('http') ? row.url : `${window.location.origin}${row.url}`
  await copy(fullUrl)
  feedback.message.success('公开访问链接已复制到剪贴板')
}

async function handleCopySha(sha256: string): Promise<void> {
  if (!sha256) return
  await copy(sha256)
  feedback.message.success('SHA256 摘要已复制')
}

async function handleDeleteFile(id: number): Promise<void> {
  const res = await fileApi.delete({ id })
  feedback.message.success(res.msg || '删除成功')
  await tableRef.value?.handleSearch()
}

onBeforeUnmount(() => {
  cleanupPreviewUrl()
})

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
