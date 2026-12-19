<template>
  <div class="flex flex-col gap-4">
    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="notifyApi.getList"
      @reset="handleResetUserId"
    >
      <template #queryBar>
        <el-input
          v-model="userIdInput"
          clearable
          class="w-36!"
          placeholder="请输入接收人 ID"
          @update:model-value="handleUserIdInput"
        />
        <el-input
          v-model="queryItems.template_code"
          clearable
          class="w-44!"
          placeholder="请输入模板编码"
        />
        <DictSelect
          v-model="queryItems.template_type"
          dict-type="system_notice_type"
          value-type="number"
          class="w-36!"
          placeholder="请选择类型"
        />
        <el-select
          v-model="queryItems.read_status"
          clearable
          class="w-36!"
          placeholder="请选择已读状态"
        >
          <el-option label="未读" :value="false" />
          <el-option label="已读" :value="true" />
        </el-select>
      </template>

      <el-table-column prop="user_id" label="接收人 ID" width="110" align="center" />

      <el-table-column label="模板编码" min-width="150">
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.template_code }}</code>
        </template>
      </el-table-column>

      <el-table-column prop="template_nickname" label="发送人" min-width="110" show-overflow-tooltip />

      <el-table-column label="消息类型" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_notice_type" :value="row.template_type" />
        </template>
      </el-table-column>

      <el-table-column prop="template_content" label="消息内容" min-width="260" show-overflow-tooltip />

      <el-table-column label="已读状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.read_status ? 'success' : 'warning'" size="small">
            {{ row.read_status ? '已读' : '未读' }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="已读时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.read_time) }}
        </template>
      </el-table-column>

      <el-table-column label="发送时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column label="操作" width="100" align="center" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDetail(row as NotifyMessageItem)">
            查看
          </el-button>
        </template>
      </el-table-column>
    </CrudTable>

    <CrudDialog
      v-model:visible="detailVisible"
      title="消息详情"
      :show-footer="false"
      width="560px"
    >
      <div v-if="activeRecord" class="space-y-4">
        <div class="rounded-lg border border-border-subtle bg-subtle p-3">
          <div class="mb-1 text-caption text-fg-muted">消息内容</div>
          <p class="whitespace-pre-wrap text-body text-fg">{{ activeRecord.template_content }}</p>
        </div>

        <div v-if="activeRecord.template_params" class="space-y-1.5">
          <div class="text-caption text-fg-muted">渲染参数</div>
          <pre class="app-scroll max-h-60 rounded-lg border border-border-subtle bg-canvas p-3 text-caption text-fg">{{
            safeFormatJson(activeRecord.template_params)
          }}</pre>
        </div>
      </div>
    </CrudDialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { notifyApi, type NotifyMessageItem, type NotifyMessageQuery } from '@/api/notify'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import type { CrudTableExpose } from '@/types/crud'
import { formatDateTime, safeFormatJson } from '@/utils/format'

const tableRef = ref<CrudTableExpose<NotifyMessageItem> | null>(null)
const queryItems = ref<NotifyMessageQuery>({})
const userIdInput = ref('')
const detailVisible = ref(false)
const activeRecord = ref<NotifyMessageItem | null>(null)

function handleUserIdInput(val: string): void {
  const trimmed = val.trim()
  if (!trimmed) {
    queryItems.value.user_id = undefined
    return
  }
  const parsed = Number(trimmed)
  queryItems.value.user_id = Number.isInteger(parsed) && parsed > 0 ? parsed : undefined
}

function handleResetUserId(): void {
  userIdInput.value = ''
}

function openDetail(row: NotifyMessageItem): void {
  activeRecord.value = row
  detailVisible.value = true
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
