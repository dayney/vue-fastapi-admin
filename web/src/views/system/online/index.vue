<template>
  <PageContainer title="在线用户">
    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="onlineApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.username"
          clearable
          class="w-44!"
          placeholder="搜索用户名"
        />
        <el-input
          v-model="queryItems.ip"
          clearable
          class="w-44!"
          placeholder="搜索登录 IP"
        />
      </template>

      <el-table-column prop="username" label="用户名" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="flex items-center gap-2">
            <span class="font-medium text-fg">{{ row.username }}</span>
            <el-tag v-if="row.is_current" type="success" size="small" effect="light">
              当前会话
            </el-tag>
          </div>
          <div v-if="row.nickname" class="text-caption text-fg-muted">{{ row.nickname }}</div>
        </template>
      </el-table-column>

      <el-table-column prop="dept_name" label="所属部门" min-width="120" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.dept_name || '-' }}
        </template>
      </el-table-column>

      <el-table-column prop="ip" label="登录 IP" min-width="130" show-overflow-tooltip />

      <el-table-column prop="user_agent" label="客户端 UA" min-width="220" show-overflow-tooltip />

      <el-table-column prop="created_at" label="登录时间" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column prop="last_active_at" label="最后活跃" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.last_active_at) }}
        </template>
      </el-table-column>

      <el-table-column label="操作" width="110" align="center" fixed="right">
        <template #default="{ row }">
          <el-popconfirm
            v-if="hasPerm('system:online:force_logout') && !row.is_current"
            :title="`确定要强制下线用户「${row.username}」的该会话吗？`"
            @confirm="handleForceLogout(row as OnlineSessionItem)"
          >
            <template #reference>
              <el-button type="danger" link :loading="kickingId === row.session_id">
                强退
              </el-button>
            </template>
          </el-popconfirm>
          <span v-else-if="row.is_current" class="text-caption text-fg-muted">
            当前会话
          </span>
        </template>
      </el-table-column>
    </CrudTable>
  </PageContainer>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { onlineApi, type OnlineSessionItem, type OnlineSessionQuery } from '@/api/online'
import CrudTable from '@/components/crud/CrudTable.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'SystemOnline' })

const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<OnlineSessionItem> | null>(null)
const queryItems = ref<OnlineSessionQuery>({})
const kickingId = ref('')

async function handleForceLogout(row: OnlineSessionItem): Promise<void> {
  kickingId.value = row.session_id
  try {
    const res = await onlineApi.forceLogout({ session_id: row.session_id })
    feedback.message.success(res.msg || '已强制下线该会话')
    await tableRef.value?.reload()
  } finally {
    kickingId.value = ''
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
