<template>
  <div class="w-full">
    <el-upload
      :file-list="fileList"
      action="#"
      :accept="accept"
      :drag="drag"
      :limit="1"
      :disabled="disabled || uploading"
      :before-upload="handleBeforeUpload"
      :http-request="handleCustomUpload"
      :on-change="handleFileChange"
      :on-remove="handleRemove"
    >
      <template v-if="drag">
        <div class="flex flex-col items-center justify-center gap-2 py-4">
          <AppIcon
            :icon="uploading ? 'svg-spinners:ring-resize' : 'material-symbols:cloud-upload-outline'"
            size="xl"
            class="text-primary"
          />
          <p class="text-body text-fg-secondary">{{ t('components.upload.dragOrClick') }}</p>
          <p class="text-caption text-fg-muted">
            {{ t('components.upload.fileLimitTip', { size: maxSizeMb }) }}
          </p>
        </div>
      </template>
      <template v-else>
        <el-button type="primary" :loading="uploading" :disabled="disabled">
          <AppIcon icon="material-symbols:upload-file-outline" size="sm" class="mr-1.5" />
          {{ t('components.upload.clickToUpload') }}
        </el-button>
      </template>
    </el-upload>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { UploadFile, UploadFiles, UploadRawFile, UploadRequestOptions, UploadUserFile } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { http } from '@/api/request'
import AppIcon from '@/components/icon/AppIcon.vue'
import type { ApiResponse } from '@/types/api'
import type { FileRecordItem } from '@/types/common'
import { feedback } from '@/utils/feedback'

const props = withDefaults(
  defineProps<{
    bizType?: string
    bizId?: number
    isPublic?: boolean
    maxSizeMb?: number
    accept?: string
    valueMode?: 'id' | 'url'
    disabled?: boolean
    drag?: boolean
  }>(),
  {
    bizType: '',
    bizId: undefined,
    isPublic: false,
    maxSizeMb: 10,
    accept: '',
    valueMode: 'id',
    disabled: false,
    drag: true,
  },
)

const modelValue = defineModel<number | string | null | undefined>()

const emit = defineEmits<{
  uploaded: [file: FileRecordItem]
  removed: []
}>()

const { t } = useI18n()
const uploading = ref(false)
const fileList = ref<UploadUserFile[]>([])

function handleBeforeUpload(rawFile: UploadRawFile): boolean {
  const maxBytes = props.maxSizeMb * 1024 * 1024
  if (rawFile.size > maxBytes) {
    feedback.message.error(t('components.upload.sizeExceeded', { size: props.maxSizeMb }))
    return false
  }
  return true
}

async function handleCustomUpload(options: UploadRequestOptions): Promise<void> {
  const formData = new FormData()
  formData.append('file', options.file)
  formData.append('is_public', String(props.isPublic))
  if (props.bizType) {
    formData.append('biz_type', props.bizType)
  }
  if (props.bizId !== undefined) {
    formData.append('biz_id', String(props.bizId))
  }

  uploading.value = true
  try {
    const res = await http.post<ApiResponse<FileRecordItem>>('/file/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    const record = res.data
    modelValue.value = props.valueMode === 'id' ? record.id : record.url
    emit('uploaded', record)
    feedback.message.success(res.msg || t('components.upload.uploadSuccess'))
    options.onSuccess(res)
  } catch (err) {
    options.onError(err as never)
  } finally {
    uploading.value = false
  }
}

function handleFileChange(_file: UploadFile, uploadFiles: UploadFiles): void {
  fileList.value = uploadFiles
}

function handleRemove(): void {
  fileList.value = []
  modelValue.value = props.valueMode === 'id' ? null : ''
  emit('removed')
}
</script>
