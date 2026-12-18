<template>
  <div class="inline-flex flex-col gap-2">
    <div
      v-if="displayImageUrl"
      class="group relative h-28 w-28 overflow-hidden rounded-xl border border-default bg-subtle"
    >
      <img
        :src="displayImageUrl"
        :alt="t('components.upload.preview')"
        class="h-full w-full object-cover"
      />
      <div
        class="absolute inset-0 flex items-center justify-center gap-2 bg-canvas/80 opacity-0 transition-opacity group-hover:opacity-100"
      >
        <el-button circle size="small" @click="previewVisible = true">
          <AppIcon icon="material-symbols:visibility-outline" size="xs" />
        </el-button>
        <el-button
          v-if="!disabled"
          circle
          size="small"
          type="danger"
          @click="handleRemove"
        >
          <AppIcon icon="material-symbols:delete-outline" size="xs" />
        </el-button>
      </div>
    </div>

    <el-upload
      v-else
      action="#"
      :accept="accept"
      :disabled="disabled || uploading"
      :show-file-list="false"
      :before-upload="handleBeforeUpload"
      :http-request="handleCustomUpload"
    >
      <div
        class="flex h-28 w-28 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-default bg-subtle text-fg-muted transition-colors hover:border-primary hover:text-primary"
      >
        <AppIcon
          :icon="uploading ? 'svg-spinners:ring-resize' : 'material-symbols:add-photo-alternate-outline'"
          size="xl"
        />
        <span class="text-caption">{{ t('components.upload.clickToUpload') }}</span>
      </div>
    </el-upload>

    <p v-if="showTip" class="text-caption text-fg-muted">
      {{ t('components.upload.imageLimitTip', { accept: acceptLabel, size: maxSizeMb }) }}
    </p>

    <el-dialog v-model="previewVisible" :title="t('components.upload.preview')" width="520px" align-center>
      <div class="flex justify-center">
        <img :src="displayImageUrl" :alt="t('components.upload.preview')" class="max-h-96 rounded-lg object-contain" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { UploadRawFile, UploadRequestOptions } from 'element-plus'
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
    valueMode?: 'url' | 'id'
    previewUrl?: string
    disabled?: boolean
    showTip?: boolean
  }>(),
  {
    bizType: '',
    bizId: undefined,
    isPublic: true,
    maxSizeMb: 5,
    accept: 'image/jpeg,image/png,image/gif,image/webp',
    valueMode: 'url',
    previewUrl: '',
    disabled: false,
    showTip: true,
  },
)

const modelValue = defineModel<string | number | null | undefined>()

const emit = defineEmits<{
  uploaded: [file: FileRecordItem]
  removed: []
}>()

const { t } = useI18n()
const uploading = ref(false)
const previewVisible = ref(false)
const uploadedUrl = ref('')

const displayImageUrl = computed(() => {
  if (props.valueMode === 'url') {
    return typeof modelValue.value === 'string' ? modelValue.value : ''
  }
  if (!modelValue.value) return ''
  return uploadedUrl.value || props.previewUrl || `/api/v1/file/download/${modelValue.value}`
})

const acceptLabel = computed(() =>
  props.accept
    .split(',')
    .map((item) => item.replace('image/', '').toUpperCase())
    .join(' / '),
)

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
    uploadedUrl.value = record.url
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

function handleRemove(): void {
  uploadedUrl.value = ''
  modelValue.value = props.valueMode === 'id' ? null : ''
  emit('removed')
}
</script>
