<template>
  <div class="flex flex-col gap-4">
    <QueryBar v-if="$slots.queryBar" @search="handleSearch" @reset="handleReset">
      <div class="flex flex-wrap items-center gap-3" @keyup.enter="handleSearch">
        <slot name="queryBar" />
      </div>
    </QueryBar>

    <div class="rounded-xl border border-default bg-surface p-4 shadow-card">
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
        <slot />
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
import { nextTick, ref } from 'vue'
import { ElLoading } from 'element-plus'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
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

const initQuerySnapshot: TQuery = { ...queryItems.value }
const loading = ref(false)
const tableData = ref<TRow[]>([])
const page = ref(1)
const pageSize = ref(10)
const total = ref(0)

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
