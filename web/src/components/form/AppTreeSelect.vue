<template>
  <!-- @vue-expect-error Element Plus 2.14 ElTreeSelect .d.ts 未导出 update:modelValue 事件 -->
  <el-tree-select
    v-model="modelValue"
    :data="data"
    node-key="id"
    value-key="id"
    :props="{ label: 'name', children: 'children', disabled: 'disabled' }"
    check-strictly
    default-expand-all
    :clearable="clearable"
    :disabled="disabled"
    :placeholder="placeholder"
    class="w-full"
  />
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    data: any[]
    clearable?: boolean
    disabled?: boolean
    placeholder?: string
  }>(),
  {
    clearable: false,
    disabled: false,
    placeholder: '',
  },
)

const modelValue = defineModel<number | undefined>()
</script>
