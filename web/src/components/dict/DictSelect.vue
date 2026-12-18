<template>
  <el-select
    :model-value="modelValue"
    :placeholder="placeholder || t('components.dict.emptyOption')"
    :clearable="clearable"
    :disabled="disabled"
    :multiple="multiple"
    class="w-full"
    @update:model-value="(val) => emit('update:modelValue', val as T)"
  >
    <el-option
      v-for="item in parsedOptions"
      :key="String(item.parsedValue)"
      :label="item.displayLabel"
      :value="item.parsedValue"
    />
  </el-select>
</template>

<script setup lang="ts" generic="T extends string | number | Array<string | number> | undefined = string | number | undefined">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useDict } from '@/composables/useDict'

const props = withDefaults(
  defineProps<{
    modelValue?: T
    dictType: string
    placeholder?: string
    clearable?: boolean
    disabled?: boolean
    multiple?: boolean
    valueType?: 'string' | 'number'
  }>(),
  {
    modelValue: undefined,
    placeholder: '',
    clearable: true,
    disabled: false,
    multiple: false,
    valueType: 'string',
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: T]
}>()

const { t } = useI18n()
const { getOptions } = useDict(props.dictType)

const parsedOptions = computed(() =>
  getOptions(props.dictType).map((item) => ({
    ...item,
    parsedValue: props.valueType === 'number' ? Number(item.value) : item.value,
  })),
)
</script>
