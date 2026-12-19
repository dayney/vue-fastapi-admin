<template>
  <PageContainer :title="t('views.profile.title')">
    <div class="rounded-xl border border-default bg-surface p-6 shadow-card">
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <!-- 基本资料 -->
        <el-tab-pane :label="t('views.profile.basicTab')" name="basic">
          <el-form
            ref="infoFormRef"
            :model="infoForm"
            :rules="infoRules"
            label-width="110px"
            class="mt-4 max-w-lg"
          >
            <el-form-item :label="t('views.profile.avatar')">
              <div class="flex items-center gap-4">
                <el-upload
                  action="#"
                  accept="image/jpeg,image/png,image/gif,image/webp"
                  :show-file-list="false"
                  :disabled="avatarUploading"
                  :before-upload="handleBeforeAvatarUpload"
                  :http-request="handleAvatarUpload"
                >
                  <div class="group relative inline-flex cursor-pointer items-center justify-center">
                    <el-avatar :size="72" :src="infoForm.avatar">
                      {{ infoForm.username.slice(0, 1).toUpperCase() }}
                    </el-avatar>
                    <div
                      class="absolute inset-0 flex items-center justify-center rounded-full bg-canvas/70 opacity-0 transition-opacity group-hover:opacity-100"
                    >
                      <AppIcon
                        :icon="avatarUploading ? 'svg-spinners:ring-resize' : 'material-symbols:photo-camera-outline'"
                        size="md"
                        class="text-fg"
                      />
                    </div>
                  </div>
                </el-upload>
                <span class="text-caption text-fg-muted">
                  {{ avatarUploading ? t('views.profile.avatarUploading') : t('views.profile.avatarUploadTip') }}
                </span>
              </div>
            </el-form-item>

            <el-form-item :label="t('views.profile.username')" prop="username">
              <el-input
                v-model="infoForm.username"
                :placeholder="t('views.profile.usernamePlaceholder')"
                clearable
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.email')" prop="email">
              <el-input
                v-model="infoForm.email"
                :placeholder="t('views.profile.emailPlaceholder')"
                clearable
              />
            </el-form-item>

            <el-form-item>
              <el-button type="primary" :loading="infoLoading" @click="handleUpdateProfile">
                {{ t('views.profile.updateProfileBtn') }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>

        <!-- 修改密码 -->
        <el-tab-pane :label="t('views.profile.passwordTab')" name="password">
          <el-form
            ref="passwordFormRef"
            :model="passwordForm"
            :rules="passwordRules"
            label-width="140px"
            class="mt-4 max-w-lg"
          >
            <el-form-item :label="t('views.profile.oldPassword')" prop="old_password">
              <el-input
                v-model="passwordForm.old_password"
                type="password"
                show-password
                :placeholder="t('views.profile.oldPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.newPassword')" prop="new_password">
              <el-input
                v-model="passwordForm.new_password"
                type="password"
                show-password
                :disabled="!passwordForm.old_password"
                :placeholder="t('views.profile.newPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.confirmPassword')" prop="confirm_password">
              <el-input
                v-model="passwordForm.confirm_password"
                type="password"
                show-password
                :disabled="!passwordForm.new_password"
                :placeholder="t('views.profile.confirmPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item>
              <el-button type="primary" :loading="passwordLoading" @click="handleUpdatePassword">
                {{ t('views.profile.updatePasswordBtn') }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>

        <!-- 我的登录记录 -->
        <el-tab-pane :label="t('views.profile.loginLogsTab')" name="loginLogs">
          <div class="mt-2">
            <CrudTable
              ref="loginLogTableRef"
              :get-data="authApi.getMyLoginLogs"
            >
              <el-table-column prop="log_type" :label="t('views.profile.logType')" width="110" align="center">
                <template #default="{ row }">
                  <DictTag dict-type="system_login_type" :value="row.log_type" />
                </template>
              </el-table-column>
              <el-table-column prop="result" :label="t('views.profile.loginResult')" width="120" align="center">
                <template #default="{ row }">
                  <DictTag dict-type="system_login_result" :value="row.result" />
                </template>
              </el-table-column>
              <el-table-column prop="fail_reason" :label="t('views.profile.failReason')" min-width="150" show-overflow-tooltip>
                <template #default="{ row }">
                  {{ row.fail_reason || '-' }}
                </template>
              </el-table-column>
              <el-table-column prop="user_ip" :label="t('views.profile.ip')" min-width="130" show-overflow-tooltip />
              <el-table-column prop="user_agent" :label="t('views.profile.userAgent')" min-width="200" show-overflow-tooltip />
              <el-table-column prop="created_at" :label="t('views.profile.createdAt')" min-width="165" align="center">
                <template #default="{ row }">
                  {{ formatDateTime(row.created_at) }}
                </template>
              </el-table-column>
            </CrudTable>
          </div>
        </el-tab-pane>

        <!-- 我的在线设备 -->
        <el-tab-pane :label="t('views.profile.devicesTab')" name="devices">
          <div class="mt-2">
            <div class="mb-3 flex justify-end">
              <el-button size="small" :loading="sessionsLoading" @click="loadMySessions">
                <AppIcon icon="material-symbols:refresh" size="xs" class="mr-1" />
                {{ t('common.refresh') }}
              </el-button>
            </div>
            <el-table v-loading="sessionsLoading" :data="mySessions" stripe class="w-full">
              <el-table-column prop="ip" :label="t('views.profile.ip')" min-width="135">
                <template #default="{ row }">
                  <div class="flex items-center gap-2">
                    <span>{{ row.ip || '-' }}</span>
                    <el-tag v-if="row.is_current" type="success" size="small" effect="light">
                      {{ t('views.profile.currentDeviceTag') }}
                    </el-tag>
                  </div>
                </template>
              </el-table-column>
              <el-table-column prop="user_agent" :label="t('views.profile.userAgent')" min-width="220" show-overflow-tooltip />
              <el-table-column prop="created_at" :label="t('views.profile.createdAt')" min-width="165" align="center">
                <template #default="{ row }">
                  {{ formatDateTime(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column prop="last_active_at" :label="t('views.profile.lastActiveAt')" min-width="165" align="center">
                <template #default="{ row }">
                  {{ formatDateTime(row.last_active_at) }}
                </template>
              </el-table-column>
              <el-table-column prop="expires_at" :label="t('views.profile.expiresAt')" min-width="165" align="center">
                <template #default="{ row }">
                  {{ formatDateTime(row.expires_at) }}
                </template>
              </el-table-column>
              <el-table-column :label="t('common.actions')" width="110" align="center" fixed="right">
                <template #default="{ row }">
                  <el-popconfirm
                    v-if="!row.is_current"
                    :title="t('views.profile.kickDeviceConfirm')"
                    @confirm="handleKickDevice(row.session_id)"
                  >
                    <template #reference>
                      <el-button type="danger" link :loading="kickingSessionId === row.session_id">
                        {{ t('views.profile.kickDeviceBtn') }}
                      </el-button>
                    </template>
                  </el-popconfirm>
                  <span v-else class="text-caption text-fg-muted">
                    {{ t('views.profile.currentDeviceTag') }}
                  </span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-tab-pane>

        <!-- 我的消息 -->
        <el-tab-pane :label="t('views.profile.messagesTab')" name="messages">
          <div class="mt-2">
            <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-1 rounded-lg bg-subtle p-1">
                <el-button
                  v-for="opt in MESSAGE_FILTER_OPTIONS"
                  :key="opt.key"
                  :type="messageFilter === opt.key ? 'primary' : 'default'"
                  :text="messageFilter !== opt.key"
                  size="small"
                  @click="handleMessageFilterChange(opt.key)"
                >
                  {{ t(opt.labelKey) }}
                </el-button>
              </div>
              <div class="flex items-center gap-2">
                <el-button
                  size="small"
                  :loading="messagesLoading"
                  @click="loadMyMessages"
                >
                  <AppIcon icon="material-symbols:refresh" size="xs" class="mr-1" />
                  {{ t('common.refresh') }}
                </el-button>
                <el-button
                  type="primary"
                  size="small"
                  :loading="markingAllMessages"
                  :disabled="!myMessages.some((item) => !item.read_status)"
                  @click="handleMarkAllMessagesRead"
                >
                  {{ t('views.profile.markAllReadBtn') }}
                </el-button>
              </div>
            </div>

            <el-table v-loading="messagesLoading" :data="myMessages" stripe class="w-full">
              <el-table-column prop="template_type" :label="t('views.profile.messageType')" width="110" align="center">
                <template #default="{ row }">
                  <DictTag dict-type="system_notice_type" :value="row.template_type" />
                </template>
              </el-table-column>
              <el-table-column prop="template_nickname" :label="t('views.profile.messageSender')" width="140" show-overflow-tooltip />
              <el-table-column prop="template_content" :label="t('views.profile.messageContent')" min-width="260" show-overflow-tooltip />
              <el-table-column prop="read_status" :label="t('views.profile.messageStatus')" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.read_status ? 'info' : 'warning'" size="small" effect="light">
                    {{ row.read_status ? t('views.profile.messageReadTag') : t('views.profile.messageUnreadTag') }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="created_at" :label="t('views.profile.messageTime')" width="170" align="center">
                <template #default="{ row }">
                  {{ formatDateTime(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column :label="t('common.actions')" width="120" align="center" fixed="right">
                <template #default="{ row }">
                  <el-button
                    v-if="!row.read_status"
                    type="primary"
                    link
                    :loading="markingMessageId === row.id"
                    @click="handleMarkMessageRead(row.id)"
                  >
                    {{ t('views.profile.markReadBtn') }}
                  </el-button>
                  <span v-else class="text-caption text-fg-muted">
                    {{ t('views.profile.messageReadTag') }}
                  </span>
                </template>
              </el-table-column>
            </el-table>

            <div class="mt-4 flex justify-end">
              <el-pagination
                v-model:current-page="messageQuery.page"
                v-model:page-size="messageQuery.page_size"
                :total="messageTotal"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                @current-change="loadMyMessages"
                @size-change="handleMessageSizeChange"
              />
            </div>
          </div>
        </el-tab-pane>

        <!-- 个人偏好 -->
        <el-tab-pane :label="t('views.profile.preferencesTab')" name="preferences">
          <el-form label-width="120px" class="mt-4 max-w-lg">
            <el-form-item :label="t('views.profile.languageLabel')">
              <el-select v-model="prefForm.locale" class="w-full">
                <el-option
                  v-for="item in LOCALE_OPTIONS"
                  :key="item.value"
                  :label="t(item.labelKey)"
                  :value="item.value"
                />
              </el-select>
            </el-form-item>

            <el-form-item :label="t('views.profile.darkModeLabel')">
              <div class="flex flex-col gap-1">
                <el-switch
                  :model-value="prefForm.dark"
                  @change="(val) => (prefForm.dark = Boolean(val))"
                />
                <span class="text-caption text-fg-muted">{{ t('views.profile.darkModeDesc') }}</span>
              </div>
            </el-form-item>

            <el-form-item>
              <el-button type="primary" :loading="prefLoading" @click="handleSavePreferences">
                {{ t('views.profile.savePreferencesBtn') }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElLoading, type FormInstance, type FormRules, type UploadRawFile, type UploadRequestOptions } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { userApi } from '@/api'
import { authApi, type MyLoginLogItem, type MySessionItem } from '@/api/auth'
import { notifyApi, type NotifyMessageItem } from '@/api/notify'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { LOCALE_OPTIONS, normalizeLocale, type SupportedLocale } from '@/i18n'
import { useAppStore, useUserStore } from '@/stores'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'Profile' })

const vLoading = ElLoading.directive

const ALLOWED_AVATAR_TYPES = new Set(['image/jpeg', 'image/png', 'image/gif', 'image/webp'])
const MAX_AVATAR_BYTES = 5 * 1024 * 1024
const VALID_TABS = new Set(['basic', 'password', 'loginLogs', 'devices', 'preferences', 'messages'])

type MessageFilterKey = 'all' | 'unread'

const MESSAGE_FILTER_OPTIONS: ReadonlyArray<{ key: MessageFilterKey; labelKey: string }> = [
  { key: 'all', labelKey: 'views.profile.messagesFilterAll' },
  { key: 'unread', labelKey: 'views.profile.messagesFilterUnread' },
]

const { t } = useI18n()
const route = useRoute()
const appStore = useAppStore()
const userStore = useUserStore()
const activeTab = ref<string | number>('basic')

const infoFormRef = ref<FormInstance | null>(null)
const infoLoading = ref(false)
const avatarUploading = ref(false)
const infoForm = reactive({
  avatar: userStore.avatar,
  username: userStore.name,
  email: userStore.email,
})

watch(
  () => [userStore.avatar, userStore.name, userStore.email] as const,
  ([avatar, username, email]) => {
    infoForm.avatar = avatar
    infoForm.username = username
    infoForm.email = email
  },
)

const EMAIL_RE = /^[a-zA-Z0-9._-]+@[a-zA-Z0-9_-]+(\.[a-zA-Z0-9_-]+)+$/

const infoRules = computed<FormRules>(() => ({
  username: [{ required: true, message: t('views.profile.usernameRequired'), trigger: 'blur' }],
  email: [
    { required: true, message: t('views.profile.emailRequired'), trigger: 'blur' },
    {
      trigger: 'blur',
      validator: (_rule, value: string, callback) => {
        if (!EMAIL_RE.test(value)) {
          callback(new Error(t('views.profile.emailInvalid')))
          return
        }
        callback()
      },
    },
  ],
}))

function handleBeforeAvatarUpload(rawFile: UploadRawFile): boolean {
  if (!ALLOWED_AVATAR_TYPES.has(rawFile.type)) {
    feedback.message.error(t('views.profile.avatarTypeError'))
    return false
  }
  if (rawFile.size > MAX_AVATAR_BYTES) {
    feedback.message.error(t('views.profile.avatarSizeError'))
    return false
  }
  return true
}

async function handleAvatarUpload(options: UploadRequestOptions): Promise<void> {
  avatarUploading.value = true
  try {
    const res = await authApi.uploadAvatar(options.file)
    infoForm.avatar = res.data.url
    userStore.setUserInfo({
      avatar: res.data.url,
      avatar_file_id: res.data.file_id,
    })
    feedback.message.success(res.msg || t('views.profile.avatarUploadSuccess'))
    options.onSuccess(res)
  } catch (err) {
    options.onError(err as never)
  } finally {
    avatarUploading.value = false
  }
}

async function handleUpdateProfile(): Promise<void> {
  const formEl = infoFormRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid || !userStore.userId) return

  // ⚠️ [Bug Fix] 原逻辑在 validate 之前设置 isLoading = true，校验失败时直接 return 导致永久 loading；并修复遗留 is_active -> status 字段对齐
  // 原因：后端 UserUpdate 接口使用 status(0正常 1停用)，旧版 is_active 已废弃
  // 修复：先完成表单校验，使用 status: userStore.status 提交并在 finally 释放 loading
  infoLoading.value = true
  try {
    const res = await userApi.update({
      id: userStore.userId,
      username: infoForm.username.trim(),
      email: infoForm.email.trim(),
      status: userStore.status,
      is_superuser: userStore.isSuperUser,
      role_ids: userStore.roles.map((role) => role.id),
    })
    userStore.setUserInfo({
      username: infoForm.username.trim(),
      email: infoForm.email.trim(),
    })
    feedback.message.success(res.msg || t('views.profile.profileUpdateSuccess'))
  } finally {
    infoLoading.value = false
  }
}

const passwordFormRef = ref<FormInstance | null>(null)
const passwordLoading = ref(false)
const passwordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const passwordRules = computed<FormRules>(() => ({
  old_password: [{ required: true, message: t('views.profile.oldPasswordRequired'), trigger: 'blur' }],
  new_password: [{ required: true, message: t('views.profile.newPasswordRequired'), trigger: 'blur' }],
  confirm_password: [
    { required: true, message: t('views.profile.confirmPasswordRequired'), trigger: 'blur' },
    {
      trigger: ['blur', 'change'],
      validator: (_rule, value: string, callback) => {
        if (value !== passwordForm.new_password) {
          callback(new Error(t('views.profile.passwordMismatch')))
          return
        }
        callback()
      },
    },
  ],
}))

async function handleUpdatePassword(): Promise<void> {
  const formEl = passwordFormRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  passwordLoading.value = true
  try {
    const res = await authApi.updatePassword({
      old_password: passwordForm.old_password,
      new_password: passwordForm.new_password,
    })
    feedback.message.success(res.msg || t('views.profile.passwordUpdateSuccess'))
    passwordForm.old_password = ''
    passwordForm.new_password = ''
    passwordForm.confirm_password = ''
    formEl.resetFields()
  } finally {
    passwordLoading.value = false
  }
}

const loginLogTableRef = ref<CrudTableExpose<MyLoginLogItem> | null>(null)
const loginLogsLoaded = ref(false)

const sessionsLoading = ref(false)
const mySessions = ref<MySessionItem[]>([])
const kickingSessionId = ref('')

async function loadMySessions(): Promise<void> {
  sessionsLoading.value = true
  try {
    const res = await authApi.getMySessions()
    mySessions.value = res.data
  } finally {
    sessionsLoading.value = false
  }
}

async function handleKickDevice(sessionId: string): Promise<void> {
  kickingSessionId.value = sessionId
  try {
    const res = await authApi.kickMySession({ session_id: sessionId })
    feedback.message.success(res.msg || t('views.profile.kickDeviceSuccess'))
    await loadMySessions()
  } finally {
    kickingSessionId.value = ''
  }
}

const prefLoading = ref(false)
const prefForm = reactive<{ locale: SupportedLocale; dark: boolean }>({
  locale: appStore.locale,
  dark: appStore.isDark,
})

function syncPrefsFromUser(): void {
  const prefs = userStore.userInfo.preferences
  if (prefs && typeof prefs === 'object') {
    if (typeof prefs.locale === 'string') {
      prefForm.locale = normalizeLocale(prefs.locale)
    }
    if (typeof prefs.dark === 'boolean') {
      prefForm.dark = prefs.dark
    }
  }
}

async function handleSavePreferences(): Promise<void> {
  prefLoading.value = true
  try {
    const payload = {
      locale: prefForm.locale,
      dark: prefForm.dark,
    }
    const res = await authApi.savePreferences(payload)
    appStore.setLocale(prefForm.locale)
    appStore.setDark(prefForm.dark)
    userStore.setUserInfo({ preferences: res.data })
    feedback.message.success(t('views.profile.preferencesSaveSuccess'))
  } finally {
    prefLoading.value = false
  }
}

const messagesLoading = ref(false)
const markingAllMessages = ref(false)
const markingMessageId = ref<number | null>(null)
const messageFilter = ref<MessageFilterKey>('all')
const myMessages = ref<NotifyMessageItem[]>([])
const messageTotal = ref(0)
const messageQuery = reactive({
  page: 1,
  page_size: 10,
})

async function loadMyMessages(): Promise<void> {
  messagesLoading.value = true
  try {
    const res = await notifyApi.getMyList({
      page: messageQuery.page,
      page_size: messageQuery.page_size,
      read_status: messageFilter.value === 'unread' ? false : undefined,
    })
    myMessages.value = res.data
    messageTotal.value = res.total
  } finally {
    messagesLoading.value = false
  }
}

function handleMessageFilterChange(key: MessageFilterKey): void {
  if (messageFilter.value === key) return
  messageFilter.value = key
  messageQuery.page = 1
  void loadMyMessages()
}

function handleMessageSizeChange(): void {
  messageQuery.page = 1
  void loadMyMessages()
}

async function handleMarkMessageRead(id: number): Promise<void> {
  markingMessageId.value = id
  try {
    const res = await notifyApi.markRead({ id })
    feedback.message.success(res.msg || t('views.profile.markReadSuccess'))
    await loadMyMessages()
  } finally {
    markingMessageId.value = null
  }
}

async function handleMarkAllMessagesRead(): Promise<void> {
  markingAllMessages.value = true
  try {
    const res = await notifyApi.markAllRead()
    feedback.message.success(res.msg || t('views.profile.markAllReadSuccess'))
    await loadMyMessages()
  } finally {
    markingAllMessages.value = false
  }
}

function handleTabChange(tabName: string | number): void {
  if (tabName === 'loginLogs' && !loginLogsLoaded.value) {
    loginLogsLoaded.value = true
    void loginLogTableRef.value?.handleSearch()
  } else if (tabName === 'devices') {
    void loadMySessions()
  } else if (tabName === 'messages') {
    void loadMyMessages()
  } else if (tabName === 'preferences') {
    syncPrefsFromUser()
  }
}

function applyRouteTab(rawTab: unknown): void {
  if (typeof rawTab === 'string' && VALID_TABS.has(rawTab)) {
    activeTab.value = rawTab
    handleTabChange(rawTab)
  }
}

watch(
  () => route.query.tab,
  (tab) => {
    applyRouteTab(tab)
  },
)

onMounted(() => {
  syncPrefsFromUser()
  applyRouteTab(route.query.tab)
})
</script>
