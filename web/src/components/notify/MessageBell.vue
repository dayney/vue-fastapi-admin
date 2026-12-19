<template>
  <el-popover
    v-model:visible="popoverVisible"
    placement="bottom-end"
    :width="380"
    trigger="click"
    @before-enter="handlePopoverShow"
  >
    <template #reference>
      <button
        type="button"
        class="relative flex h-8 w-8 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
        :title="t('components.messageBell.tooltip')"
      >
        <el-badge :value="unreadCount" :hidden="unreadCount <= 0" :max="99">
          <AppIcon icon="material-symbols:notifications-outline" size="md" />
        </el-badge>
      </button>
    </template>

    <div class="flex flex-col gap-3">
      <!-- 顶部标题与全部已读 -->
      <div class="flex items-center justify-between border-b border-border-subtle pb-2.5">
        <div class="flex items-center gap-2">
          <span class="text-body font-semibold text-fg">
            {{ t('components.messageBell.title') }}
          </span>
          <el-tag v-if="unreadCount > 0" type="danger" size="small" effect="light">
            {{ unreadCount }}
          </el-tag>
        </div>
        <el-button
          type="primary"
          link
          size="small"
          :loading="markingAll"
          :disabled="unreadCount <= 0"
          @click="handleMarkAllRead"
        >
          {{ t('components.messageBell.markAllRead') }}
        </el-button>
      </div>

      <!-- 未读 / 全部切换 -->
      <div class="flex items-center gap-1 rounded-lg bg-subtle p-1">
        <button
          v-for="tab in FILTER_TABS"
          :key="tab.key"
          type="button"
          class="flex-1 rounded-md px-3 py-1 text-caption font-medium transition-colors"
          :class="
            activeFilter === tab.key
              ? 'bg-surface text-primary shadow-card'
              : 'text-fg-secondary hover:text-fg'
          "
          @click="handleFilterChange(tab.key)"
        >
          {{ t(tab.labelKey) }}
        </button>
      </div>

      <!-- 消息列表 -->
      <div v-loading="loading" class="app-scroll max-h-80 space-y-2 pr-1">
        <el-empty
          v-if="!loading && messages.length === 0"
          :description="
            activeFilter === 'unread'
              ? t('components.messageBell.emptyUnread')
              : t('components.messageBell.emptyAll')
          "
          :image-size="56"
        />

        <div
          v-for="item in messages"
          :key="item.id"
          class="cursor-pointer rounded-lg border p-3 transition-colors"
          :class="
            item.read_status
              ? 'border-border-subtle bg-surface hover:bg-subtle'
              : 'border-primary bg-primary-soft hover:bg-subtle'
          "
          @click="handleClickMessage(item)"
        >
          <div class="mb-1.5 flex items-center justify-between gap-2">
            <div class="flex min-w-0 items-center gap-1.5">
              <span
                class="inline-block h-2 w-2 shrink-0 rounded-full"
                :class="item.read_status ? 'bg-info-soft' : 'bg-primary'"
              />
              <DictTag dict-type="system_notice_type" :value="item.template_type" />
              <span class="truncate text-caption font-medium text-fg">
                {{ item.template_nickname }}
              </span>
            </div>
            <el-tag :type="item.read_status ? 'info' : 'warning'" size="small">
              {{
                item.read_status
                  ? t('components.messageBell.readStatus')
                  : t('components.messageBell.unreadStatus')
              }}
            </el-tag>
          </div>

          <p class="text-body text-fg-secondary">
            {{ item.template_content }}
          </p>

          <div class="mt-1.5 text-caption text-fg-muted">
            {{ formatDateTime(item.created_at) }}
          </div>
        </div>
      </div>

      <!-- 底部总数、查看全部与刷新 -->
      <div class="flex items-center justify-between border-t border-border-subtle pt-2">
        <span class="text-caption text-fg-muted">
          {{ t('components.messageBell.totalHint', { total }) }}
        </span>
        <div class="flex items-center gap-2">
          <el-button type="primary" link size="small" @click="handleViewAll">
            {{ t('components.messageBell.viewAll') }}
          </el-button>
          <el-button type="primary" link size="small" :loading="loading" @click="loadMessages">
            <AppIcon icon="material-symbols:refresh" size="xs" class="mr-1" />
            {{ t('common.refresh') }}
          </el-button>
        </div>
      </div>
    </div>
  </el-popover>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useIntervalFn } from '@vueuse/core'
import { ElBadge, ElLoading } from 'element-plus'
import 'element-plus/es/components/badge/style/css'
import { useI18n } from 'vue-i18n'
import { notifyApi, type NotifyMessageItem } from '@/api/notify'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

type MessageFilterKey = 'unread' | 'all'

const vLoading = ElLoading.directive

const FILTER_TABS: ReadonlyArray<{ key: MessageFilterKey; labelKey: string }> = [
  { key: 'unread', labelKey: 'components.messageBell.unreadTab' },
  { key: 'all', labelKey: 'components.messageBell.allTab' },
]

const { t } = useI18n()
const router = useRouter()
const popoverVisible = ref(false)
const unreadCount = ref(0)
const messages = ref<NotifyMessageItem[]>([])
const total = ref(0)
const loading = ref(false)
const markingAll = ref(false)
const activeFilter = ref<MessageFilterKey>('unread')

async function loadUnreadCount(): Promise<void> {
  const res = await notifyApi.getMyUnreadCount()
  unreadCount.value = res.data.count
}

async function loadMessages(): Promise<void> {
  loading.value = true
  try {
    const res = await notifyApi.getMyList({
      page: 1,
      page_size: 20,
      read_status: activeFilter.value === 'unread' ? false : undefined,
    })
    messages.value = res.data
    total.value = res.total
  } finally {
    loading.value = false
  }
}

async function handlePopoverShow(): Promise<void> {
  await Promise.all([loadUnreadCount(), loadMessages()])
}

function handleViewAll(): void {
  popoverVisible.value = false
  void router.push({ path: '/profile', query: { tab: 'messages' } })
}

function handleFilterChange(key: MessageFilterKey): void {
  if (activeFilter.value === key) return
  activeFilter.value = key
  void loadMessages()
}

async function handleClickMessage(item: NotifyMessageItem): Promise<void> {
  if (item.read_status) return
  const res = await notifyApi.markRead({ id: item.id })
  item.read_status = res.data.read_status
  item.read_time = res.data.read_time
  unreadCount.value = Math.max(0, unreadCount.value - 1)
  feedback.message.success(res.msg || t('components.messageBell.markReadSuccess'))
  if (activeFilter.value === 'unread') {
    messages.value = messages.value.filter((msg) => msg.id !== item.id)
    total.value = Math.max(0, total.value - 1)
  }
}

async function handleMarkAllRead(): Promise<void> {
  if (unreadCount.value <= 0) return
  markingAll.value = true
  try {
    const res = await notifyApi.markAllRead()
    unreadCount.value = 0
    feedback.message.success(res.msg || t('components.messageBell.markAllReadSuccess'))
    await loadMessages()
  } finally {
    markingAll.value = false
  }
}

useIntervalFn(() => {
  void loadUnreadCount()
}, 60000)

onMounted(() => {
  void loadUnreadCount()
})

defineExpose({
  refresh: loadUnreadCount,
})
</script>
