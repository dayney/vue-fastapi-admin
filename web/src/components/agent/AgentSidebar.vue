<template>
  <aside class="flex h-full w-64 shrink-0 flex-col border-r border-default bg-canvas">
    <div class="shrink-0 p-3">
      <el-button type="primary" plain class="w-full" @click="emit('create')">
        <AppIcon icon="mdi:plus" size="sm" class="mr-1.5" />
        新建对话
      </el-button>
    </div>

    <div class="px-3 pb-1.5 text-caption font-medium text-fg-muted">
      历史会话
    </div>

    <div v-if="loading" class="flex flex-1 items-center justify-center">
      <AppIcon icon="mdi:loading" size="md" class="animate-spin text-fg-muted" />
    </div>

    <div
      v-else-if="conversations.length === 0"
      class="flex flex-1 items-center justify-center px-4 text-center text-caption text-fg-muted"
    >
      暂无历史会话
    </div>

    <div v-else class="app-scroll flex-1 space-y-1 px-2 pb-3">
      <div
        v-for="conv in conversations"
        :key="conv.id"
        class="group flex items-center gap-1 rounded-lg px-2.5 py-2 transition-colors"
        :class="
          conv.id === activeId
            ? 'bg-primary-soft text-primary'
            : 'text-fg hover:bg-subtle'
        "
      >
        <template v-if="editingId === conv.id">
          <el-input
            v-model="editingTitle"
            size="small"
            class="flex-1"
            @keydown="handleRenameKeydown(conv.id, $event)"
            @blur="submitRename(conv.id)"
          />
        </template>

        <template v-else>
          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-2 text-left"
            @click="emit('select', conv.id)"
          >
            <AppIcon icon="mdi:message-text-outline" size="xs" class="shrink-0 opacity-80" />
            <span class="truncate text-body">{{ conv.title || '新对话' }}</span>
          </button>

          <div class="hidden shrink-0 items-center gap-0.5 group-hover:flex">
            <el-tooltip content="重命名" placement="top">
              <button
                type="button"
                class="flex h-6 w-6 items-center justify-center rounded text-fg-muted hover:bg-surface hover:text-fg"
                @click.stop="startRename(conv)"
              >
                <AppIcon icon="mdi:pencil-outline" size="xs" />
              </button>
            </el-tooltip>

            <el-popconfirm
              title="确定删除该会话吗？删除后不会影响历史计费记录。"
              @confirm="emit('delete', conv.id)"
            >
              <template #reference>
                <button
                  type="button"
                  class="flex h-6 w-6 items-center justify-center rounded text-fg-muted hover:bg-danger-soft hover:text-danger"
                  @click.stop
                >
                  <AppIcon icon="mdi:delete-outline" size="xs" />
                </button>
              </template>
            </el-popconfirm>
          </div>
        </template>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import type { AgentConversation } from '@/types/agent'

defineProps<{
  conversations: AgentConversation[]
  activeId: number | null
  loading: boolean
}>()

const emit = defineEmits<{
  create: []
  select: [id: number]
  rename: [id: number, title: string]
  delete: [id: number]
}>()

const editingId = ref<number | null>(null)
const editingTitle = ref('')

function startRename(conv: AgentConversation): void {
  editingId.value = conv.id
  editingTitle.value = conv.title
}

function cancelRename(): void {
  editingId.value = null
  editingTitle.value = ''
}

function handleRenameKeydown(id: number, evt: Event | KeyboardEvent): void {
  if (!(evt instanceof KeyboardEvent)) return
  if (evt.key === 'Enter' && !evt.isComposing) {
    evt.preventDefault()
    submitRename(id)
  } else if (evt.key === 'Escape') {
    evt.preventDefault()
    cancelRename()
  }
}

function submitRename(id: number): void {
  if (editingId.value !== id) return
  const trimmed = editingTitle.value.trim()
  editingId.value = null
  if (trimmed) {
    emit('rename', id, trimmed)
  }
}
</script>
