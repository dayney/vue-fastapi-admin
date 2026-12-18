<template>
  <div class="flex flex-col gap-4">
    <QueryBar v-if="$slots.queryBar" @search="handleSearch" @reset="handleReset">
      <div class="flex flex-wrap items-center gap-3" @keyup.enter="handleSearch">
        <slot name="queryBar" />
      </div>
    </QueryBar>

    <div class="rounded-xl border border-default bg-surface p-4 shadow-card">
      <div v-if="configurableColumns.length > 0" class="mb-3 flex items-center justify-end">
        <el-popover placement="bottom-end" :width="220" trigger="click">
          <template #reference>
            <el-button size="small" plain>
              <AppIcon icon="mdi:view-column-outline" size="sm" class="mr-1" />
              {{ t('components.crudTable.columnSettings') }}
            </el-button>
          </template>
          <div class="flex flex-col gap-2">
            <div class="flex items-center justify-between border-b border-border-subtle pb-2">
              <span class="text-caption font-semibold text-fg">
                {{ t('components.crudTable.columnSettingsTitle') }}
              </span>
              <el-button type="primary" link size="small" @click="resetColumnVisibility">
                {{ t('components.crudTable.resetColumns') }}
              </el-button>
            </div>
            <el-checkbox-group
              :model-value="checkedColumnKeys"
              class="flex flex-col gap-1.5"
              @update:model-value="handleCheckedColumnsChange"
            >
              <el-checkbox
                v-for="col in configurableColumns"
                :key="col.key"
                :value="col.key"
                :disabled="checkedColumnKeys.length <= 1 && isColVisible(col.key)"
              >
                {{ col.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-popover>
      </div>

      <el-table
        v-loading="loading"
        :data="tableData"
        :row-key="rowKey"
        :default-expand-all="defaultExpandAll"
        :tree-props="treeProps"
        :border="border"
        stripe
        class="w-full"
        @selection-change="handleSelectionChange"
      >
        <slot :is-col-visible="isColVisible" />
      </el-table>

      <div v-if="isPagination" class="mt-4 flex justify-end">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50, 100]"
          :total="total"
          background
          layout="total, sizes, prev, pager, next, jumper"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" generic="TRow extends object, TQuery extends object">
import { computed, nextTick, ref, watch } from 'vue'
import { ElLoading } from 'element-plus'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import { lStorage } from '@/utils/storage'
import QueryBar from './QueryBar.vue'

const vLoading = ElLoading.directive

const props = withDefaults(
  defineProps<{
    remote?: boolean
    isPagination?: boolean
    rowKey?: string
    defaultExpandAll?: boolean
    treeProps?: { children?: string; hasChildren?: string }
    border?: boolean
    extraParams?: Record<string, unknown>
    columnStorageKey?: string
    configurableColumns?: Array<{ key: string; label: string; defaultVisible?: boolean }>
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    getData: (params: any) => Promise<PaginatedResponse<TRow> | ApiResponse<TRow[]>>
  }>(),
  {
    remote: true,
    isPagination: true,
    rowKey: 'id',
    defaultExpandAll: false,
    treeProps: () => ({ children: 'children', hasChildren: 'hasChildren' }),
    border: false,
    extraParams: () => ({}),
    columnStorageKey: '',
    configurableColumns: () => [],
  },
)

const queryItems = defineModel<TQuery>('queryItems', {
  default: () => ({}) as TQuery,
})

const emit = defineEmits<{
  reset: []
  selectionChange: [rows: TRow[]]
  dataChange: [rows: TRow[]]
}>()

const { t } = useI18n()

const initQuerySnapshot: TQuery = { ...queryItems.value }
const loading = ref(false)
const tableData = ref<TRow[]>([])
const page = ref(1)
const pageSize = ref(10)
const total = ref(0)
const visibilityMap = ref<Record<string, boolean>>({})

const resolvedColumnStorageKey = computed(() =>
  props.columnStorageKey ? `crud_table_cols_${props.columnStorageKey}` : '',
)

function getDefaultVisibilityMap(): Record<string, boolean> {
  const map: Record<string, boolean> = {}
  for (const col of props.configurableColumns) {
    map[col.key] = col.defaultVisible !== false
  }
  return map
}

function loadColumnVisibility(): Record<string, boolean> {
  const defaults = getDefaultVisibilityMap()
  if (!resolvedColumnStorageKey.value) return defaults
  const saved = lStorage.get<Record<string, boolean>>(resolvedColumnStorageKey.value)
  if (!saved || typeof saved !== 'object') return defaults
  const merged: Record<string, boolean> = { ...defaults }
  for (const col of props.configurableColumns) {
    const persisted = saved[col.key]
    if (typeof persisted === 'boolean') {
      merged[col.key] = persisted
    }
  }
  return merged
}

function persistColumnVisibility(next: Record<string, boolean>): void {
  if (!resolvedColumnStorageKey.value) return
  lStorage.set(resolvedColumnStorageKey.value, next, null)
}

watch(
  [() => props.configurableColumns, resolvedColumnStorageKey],
  () => {
    visibilityMap.value = loadColumnVisibility()
  },
  { immediate: true },
)

const checkedColumnKeys = computed<string[]>(() =>
  props.configurableColumns
    .filter((col) => visibilityMap.value[col.key] !== false)
    .map((col) => col.key),
)

function handleCheckedColumnsChange(keys: Array<string | number | boolean>): void {
  const selected = new Set(keys.map(String))
  const next: Record<string, boolean> = {}
  for (const col of props.configurableColumns) {
    next[col.key] = selected.has(col.key)
  }
  visibilityMap.value = next
  persistColumnVisibility(next)
}

function isColVisible(key: string): boolean {
  if (props.configurableColumns.length === 0) return true
  return visibilityMap.value[key] !== false
}

function resetColumnVisibility(): void {
  const defaults = getDefaultVisibilityMap()
  visibilityMap.value = defaults
  if (resolvedColumnStorageKey.value) {
    lStorage.remove(resolvedColumnStorageKey.value)
  }
}

async function handleQuery(): Promise<void> {
  loading.value = true
  try {
    const paginationParams =
      props.isPagination && props.remote ? { page: page.value, page_size: pageSize.value } : {}
    const res = await props.getData({
      ...queryItems.value,
      ...props.extraParams,
      ...paginationParams,
    })
    tableData.value = res.data
    total.value = 'total' in res ? res.total : res.data.length
  } catch {
    tableData.value = []
    total.value = 0
  } finally {
    emit('dataChange', tableData.value as TRow[])
    loading.value = false
  }
}

async function handleSearch(): Promise<void> {
  page.value = 1
  await handleQuery()
}

async function reload(): Promise<void> {
  await handleQuery()
}

async function handleReset(): Promise<void> {
  const nextQuery: Record<string, unknown> = {}
  for (const key of Object.keys(queryItems.value)) {
    nextQuery[key] = undefined
  }
  queryItems.value = { ...nextQuery, ...initQuerySnapshot } as TQuery
  emit('reset')
  await nextTick()
  page.value = 1
  await handleQuery()
}

function handlePageChange(nextPage: number): void {
  page.value = nextPage
  if (props.remote) {
    void handleQuery()
  }
}

function handleSizeChange(nextSize: number): void {
  pageSize.value = nextSize
  page.value = 1
  if (props.remote) {
    void handleQuery()
  }
}

function handleSelectionChange(rows: unknown[]): void {
  emit('selectionChange', rows as TRow[])
}

defineExpose({
  handleSearch,
  handleReset,
  reload,
  tableData,
})
</script>
