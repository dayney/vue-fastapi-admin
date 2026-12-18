<template>
  <el-radio-group
    :model-value="radioModelValue"
    :disabled="disabled"
    @change="(val) => emit('update:modelValue', val as T)"
  >
    <template v-if="isButton">
      <el-radio-button
        v-for="item in parsedOptions"
        :key="String(item.parsedValue)"
        :value="item.parsedValue"
      >
        {{ item.displayLabel }}
      </el-radio-button>
    </template>
    <template v-else>
      <el-radio
        v-for="item in parsedOptions"
        :key="String(item.parsedValue)"
        :value="item.parsedValue"
      >
        {{ item.displayLabel }}
      </el-radio>
    </template>
  </el-radio-group>
</template>

<script setup lang="ts" generic="T extends string | number | boolean | undefined = string | number | undefined">
import { computed } from 'vue'
import { useDict } from '@/composables/useDict'

const props = withDefaults(
  defineProps<{
    modelValue?: T
    dictType: string
    disabled?: boolean
    isButton?: boolean
    valueType?: 'string' | 'number'
  }>(),
  {
    modelValue: undefined,
    disabled: false,
    isButton: false,
    valueType: 'string',
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: T]
}>()

const { getOptions } = useDict(props.dictType)

const radioModelValue = computed(() => props.modelValue as string | number | boolean | undefined)

const parsedOptions = computed(() =>
  getOptions(props.dictType).map((item) => ({
    ...item,
    parsedValue: props.valueType === 'number' ? Number(item.value) : item.value,
  })),
)
</script>
