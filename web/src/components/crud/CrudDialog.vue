<template>
  <el-dialog
    v-model="visible"
    :title="title"
    :width="width"
    :close-on-click-modal="false"
    destroy-on-close
    align-center
  >
    <slot />

    <template v-if="showFooter" #footer>
      <div class="flex justify-end gap-2">
        <slot name="footer">
          <el-button @click="visible = false">
            {{ t('common.cancel') }}
          </el-button>
          <el-button type="primary" :loading="loading" @click="emit('save')">
            {{ t('common.save') }}
          </el-button>
        </slot>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'

withDefaults(
  defineProps<{
    title?: string
    width?: string
    showFooter?: boolean
    loading?: boolean
  }>(),
  {
    title: '',
    width: '560px',
    showFooter: true,
    loading: false,
  },
)

const visible = defineModel<boolean>('visible', { required: true })

const emit = defineEmits<{
  save: []
}>()

const { t } = useI18n()
</script>
