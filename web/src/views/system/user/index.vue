<template>
  <PageContainer :title="t('views.user.title')">
    <template #action>
      <el-button
        v-permission="'system:user:create'"
        type="primary"
        @click="handleOpenAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.user.createUser') }}
      </el-button>
      <el-button
        v-permission="'system:user:import'"
        plain
        @click="importDialogVisible = true"
      >
        <AppIcon icon="material-symbols:upload" size="sm" class="mr-1.5" />
        {{ t('views.user.importUsers') }}
      </el-button>
      <el-button
        v-permission="'system:user:export'"
        plain
        :loading="exporting"
        @click="handleExportUsers"
      >
        <AppIcon icon="material-symbols:download" size="sm" class="mr-1.5" />
        {{ t('views.user.exportUsers') }}
      </el-button>
    </template>

    <div class="flex flex-col gap-4 lg:flex-row">
      <!-- 左侧部门筛选树 -->
      <aside
        class="shrink-0 rounded-xl border border-default bg-surface p-4 shadow-card transition-all lg:w-64"
      >
        <div class="mb-3 flex items-center justify-between">
          <h2 class="text-subtitle font-semibold text-fg">{{ t('views.user.deptList') }}</h2>
          <el-button
            v-if="selectedDeptId !== undefined"
            type="primary"
            link
            @click="clearDeptFilter"
          >
            {{ t('views.user.allDepts') }}
          </el-button>
        </div>

        <el-input
          v-model="deptFilterText"
          clearable
          :placeholder="t('views.user.deptSearchPlaceholder')"
          class="mb-3"
        >
          <template #prefix>
            <AppIcon icon="mdi:magnify" size="sm" class="text-fg-muted" />
          </template>
        </el-input>

        <el-tree
          ref="deptTreeRef"
          :data="deptOptions"
          node-key="id"
          :props="{ label: 'name', children: 'children' }"
          :filter-node-method="filterDeptNode"
          default-expand-all
          highlight-current
          :expand-on-click-node="false"
          @node-click="handleDeptNodeClick"
        />
      </aside>

      <!-- 右侧用户列表 -->
      <div class="min-w-0 flex-1 space-y-3">
        <!-- 批量操作工具条 -->
        <div
          v-if="hasPerm('system:user:update') || hasPerm('system:user:delete')"
          class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-default bg-surface px-4 py-2.5 shadow-card"
        >
          <span class="text-caption text-fg-secondary">
            {{ t('views.user.selectedCount', { count: selectedUsers.length }) }}
          </span>
          <div class="flex flex-wrap items-center gap-2">
            <el-button
              v-if="hasPerm('system:user:update')"
              size="small"
              type="success"
              plain
              :disabled="selectedUsers.length === 0 || batchLoading"
              @click="handleBatchStatus(0)"
            >
              {{ t('views.user.batchEnable') }}
            </el-button>
            <el-button
              v-if="hasPerm('system:user:update')"
              size="small"
              type="warning"
              plain
              :disabled="selectedUsers.length === 0 || batchLoading"
              @click="handleBatchStatus(1)"
            >
              {{ t('views.user.batchDisable') }}
            </el-button>
            <el-button
              v-if="hasPerm('system:user:delete')"
              size="small"
              type="danger"
              plain
              :disabled="selectedUsers.length === 0 || batchLoading"
              @click="handleBatchDelete"
            >
              {{ t('views.user.batchDelete') }}
            </el-button>
          </div>
        </div>

        <CrudTable
          ref="tableRef"
          v-model:query-items="queryItems"
          :extra-params="extraParams"
          :get-data="userApi.getList"
          column-storage-key="system-user"
          :configurable-columns="configurableColumns"
          @selection-change="handleSelectionChange"
        >
          <template #queryBar>
            <el-input
              v-model="queryItems.username"
              clearable
              class="w-40!"
              :placeholder="t('views.user.usernamePlaceholder')"
            />
            <el-input
              v-model="queryItems.email"
              clearable
              class="w-44!"
              :placeholder="t('views.user.emailPlaceholder')"
            />
            <el-input
              v-model="queryItems.phone"
              clearable
              class="w-36!"
              :placeholder="t('views.user.phonePlaceholder')"
            />
            <DictSelect
              v-model="queryItems.status"
              dict-type="common_status"
              value-type="number"
              class="w-32!"
              :placeholder="t('views.user.statusPlaceholder')"
            />
          </template>

          <template #default="{ isColVisible }">
            <el-table-column type="selection" width="48" align="center" />
            <el-table-column
              v-if="isColVisible('username')"
              prop="username"
              :label="t('views.user.username')"
              min-width="110"
              show-overflow-tooltip
            />
            <el-table-column
              v-if="isColVisible('nickname')"
              prop="nickname"
              :label="t('views.user.nickname')"
              min-width="110"
              show-overflow-tooltip
            >
              <template #default="{ row }">
                {{ row.nickname || row.alias || '-' }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('email')"
              prop="email"
              :label="t('views.user.email')"
              min-width="160"
              show-overflow-tooltip
            />
            <el-table-column
              v-if="isColVisible('phone')"
              prop="phone"
              :label="t('views.user.phone')"
              min-width="120"
              show-overflow-tooltip
            >
              <template #default="{ row }">
                {{ row.phone || '-' }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('sex')"
              :label="t('views.user.sex')"
              width="80"
              align="center"
            >
              <template #default="{ row }">
                <DictTag dict-type="system_user_sex" :value="row.sex" />
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('roles')"
              :label="t('views.user.roles')"
              min-width="140"
            >
              <template #default="{ row }">
                <div class="flex flex-wrap gap-1">
                  <el-tag
                    v-for="role in row.roles"
                    :key="role.id"
                    type="primary"
                    size="small"
                    effect="light"
                  >
                    {{ role.name }}
                  </el-tag>
                </div>
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('posts')"
              :label="t('views.user.posts')"
              min-width="140"
            >
              <template #default="{ row }">
                <div v-if="row.posts?.length" class="flex flex-wrap gap-1">
                  <el-tag
                    v-for="post in row.posts"
                    :key="post.id"
                    type="info"
                    size="small"
                    effect="light"
                  >
                    {{ post.name }}
                  </el-tag>
                </div>
                <span v-else class="text-fg-muted">-</span>
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('dept')"
              :label="t('views.user.dept')"
              min-width="110"
              show-overflow-tooltip
            >
              <template #default="{ row }">
                {{ row.dept?.name || '-' }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('is_superuser')"
              :label="t('views.user.isSuperuser')"
              width="95"
              align="center"
            >
              <template #default="{ row }">
                <el-tag :type="row.is_superuser ? 'warning' : 'info'" size="small">
                  {{ row.is_superuser ? t('common.yes') : t('common.no') }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('last_login')"
              :label="t('views.user.lastLogin')"
              min-width="160"
              align="center"
            >
              <template #default="{ row }">
                {{ formatDateTime(row.last_login) }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="isColVisible('status')"
              :label="t('views.user.status')"
              width="90"
              align="center"
            >
              <template #default="{ row }">
                <el-switch
                  :model-value="row.status"
                  :active-value="0"
                  :inactive-value="1"
                  :loading="togglingUserId === row.id"
                  :disabled="!hasPerm('system:user:update')"
                  @change="handleToggleStatus(row as UserWithPostsItem)"
                />
              </template>
            </el-table-column>
            <el-table-column :label="t('common.actions')" width="210" align="center" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="hasPerm('system:user:update')"
                  type="primary"
                  link
                  @click="handleOpenEdit(row as UserWithPostsItem)"
                >
                  {{ t('common.edit') }}
                </el-button>
                <el-popconfirm
                  v-if="hasPerm('system:user:delete')"
                  :title="t('common.deleteConfirm')"
                  @confirm="handleDelete({ user_id: row.id })"
                >
                  <template #reference>
                    <el-button type="danger" link>
                      {{ t('common.delete') }}
                    </el-button>
                  </template>
                </el-popconfirm>
                <el-button
                  v-if="!row.is_superuser && hasPerm('system:user:reset_password')"
                  type="warning"
                  link
                  @click="openResetPasswordDialog(row as UserWithPostsItem)"
                >
                  {{ t('views.user.resetPassword') }}
                </el-button>
              </template>
            </el-table-column>
          </template>
        </CrudTable>
      </div>
    </div>

    <CrudDialog
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      width="640px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="105px"
      >
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.user.username')" prop="username">
            <el-input v-model="modalForm.username" clearable :placeholder="t('views.user.usernamePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('views.user.nickname')" prop="nickname">
            <el-input v-model="modalForm.nickname" clearable :placeholder="t('views.user.nicknamePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('views.user.alias')" prop="alias">
            <el-input v-model="modalForm.alias" clearable :placeholder="t('views.user.aliasPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('views.user.phone')" prop="phone">
            <el-input v-model="modalForm.phone" clearable :placeholder="t('views.user.phonePlaceholder')" />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.user.email')" prop="email">
          <el-input v-model="modalForm.email" clearable :placeholder="t('views.user.emailPlaceholder')" />
        </el-form-item>

        <div v-if="modalAction === 'add'" class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.user.password')" prop="password">
            <el-input
              v-model="modalForm.password"
              type="password"
              show-password
              clearable
              :placeholder="t('views.user.passwordPlaceholder')"
            />
          </el-form-item>
          <el-form-item :label="t('views.user.confirmPassword')" prop="confirmPassword">
            <el-input
              v-model="modalForm.confirmPassword"
              type="password"
              show-password
              clearable
              :placeholder="t('views.user.confirmPasswordPlaceholder')"
            />
          </el-form-item>
        </div>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.user.sex')" prop="sex">
            <DictSelect v-model="modalForm.sex" dict-type="system_user_sex" value-type="number" :clearable="false" />
          </el-form-item>
          <el-form-item :label="t('views.user.dept')" prop="dept_id">
            <AppTreeSelect
              v-model="modalForm.dept_id"
              :data="deptOptions"
              clearable
              :placeholder="t('views.user.selectDept')"
            />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.user.posts')" prop="post_ids">
          <el-select
            v-model="modalForm.post_ids"
            multiple
            clearable
            filterable
            :placeholder="t('views.user.postsPlaceholder')"
            class="w-full"
          >
            <el-option
              v-for="post in postOptions"
              :key="post.id"
              :label="post.name"
              :value="post.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item :label="t('views.user.roles')" prop="role_ids">
          <el-checkbox-group
            :model-value="modalForm.role_ids"
            class="flex flex-wrap gap-2"
            @update:model-value="(val) => (modalForm.role_ids = val.map(Number))"
          >
            <el-checkbox
              v-for="role in roleOptions"
              :key="role.id"
              :value="role.id"
            >
              {{ role.name }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>

        <el-form-item :label="t('views.user.expireAt')" prop="expire_at">
          <el-date-picker
            v-model="modalForm.expire_at"
            type="datetime"
            clearable
            value-format="YYYY-MM-DDTHH:mm:ss[Z]"
            :placeholder="t('views.user.expireAtPlaceholder')"
            class="w-full!"
          />
        </el-form-item>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.user.status')" prop="status">
            <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
          </el-form-item>
          <el-form-item :label="t('views.user.isSuperuser')" prop="is_superuser">
            <el-switch
              :model-value="modalForm.is_superuser"
              @change="(val) => (modalForm.is_superuser = Boolean(val))"
            />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.user.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            :placeholder="t('views.user.remarkPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>

    <!-- 重置密码输入弹窗（支持自定义或留空自动生成随机强密码） -->
    <CrudDialog
      v-model:visible="resetPwdInputVisible"
      :title="t('views.user.resetPasswordDialogTitle', { username: resetPwdTarget?.username ?? '' })"
      :loading="resetPwdSubmitting"
      width="480px"
      @save="submitResetPassword"
    >
      <el-form
        ref="resetPwdFormRef"
        :model="resetPwdForm"
        :rules="resetPwdFormRules"
        label-width="90px"
      >
        <p class="mb-4 text-caption text-fg-secondary">
          {{ t('views.user.resetPasswordInputTip') }}
        </p>
        <el-form-item :label="t('views.user.resetPasswordNewLabel')" prop="new_password">
          <el-input
            v-model="resetPwdForm.new_password"
            type="password"
            show-password
            clearable
            :placeholder="t('views.user.resetPasswordInputPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>

    <!-- 重置密码结果展示弹窗 -->
    <CrudDialog
      v-model:visible="resetPwdDialogVisible"
      :title="t('views.user.resetPasswordSuccessTitle')"
      width="460px"
    >
      <div class="space-y-3">
        <p class="text-body text-fg-secondary">
          {{ t('views.user.resetPasswordSuccessTip', { username: resetPwdUsername }) }}
        </p>
        <div class="flex items-center gap-2">
          <el-input :model-value="resetPwdValue" readonly />
          <el-button type="primary" @click="copyResetPassword">
            {{ t('common.copy') }}
          </el-button>
        </div>
      </div>
      <template #footer>
        <el-button type="primary" @click="resetPwdDialogVisible = false">
          {{ t('common.confirm') }}
        </el-button>
      </template>
    </CrudDialog>

    <!-- 批量导入用户弹窗 -->
    <ImportDialog
      v-model:visible="importDialogVisible"
      :title="t('views.user.importDialogTitle')"
      accept=".csv"
      template-filename="user_import_template.csv"
      :download-template="userApi.downloadImportTemplate"
      :upload-import="userApi.importUsers"
      @success="tableRef?.handleSearch()"
    />
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import type { ElTree, FormInstance, FormRules } from 'element-plus'
import type { TreeNodeData } from 'element-plus/es/components/tree/src/tree.type'
import { useI18n } from 'vue-i18n'
import { deptApi, roleApi } from '@/api'
import { postApi, triggerBlobDownload, type PostItem } from '@/api/post'
import { userApi, type UserWithPostsItem } from '@/api/user'
import ImportDialog from '@/components/common/ImportDialog.vue'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppTreeSelect from '@/components/form/AppTreeSelect.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import { useUserStore } from '@/stores'
import type { CrudTableExpose } from '@/types/crud'
import type {
  DeptItem,
  RoleItem,
  UserQuery,
} from '@/types/system'
import { feedback } from '@/utils/feedback'
import { onDomainMutated } from '@/utils/eventBus'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '用户管理' })

interface UserFormModel {
  id?: number
  username: string
  nickname: string
  alias: string
  email: string
  phone: string
  sex: number
  password: string
  confirmPassword: string
  status: number
  is_superuser: boolean
  role_ids: number[]
  post_ids: number[]
  dept_id: number | undefined
  expire_at: string | null
  remark: string
}

const EMAIL_RE = /^[a-zA-Z0-9._-]+@[a-zA-Z0-9_-]+(\.[a-zA-Z0-9_-]+)+$/

const { t } = useI18n()
const { hasPerm } = usePermission()
const userStore = useUserStore()

const tableRef = ref<CrudTableExpose<UserWithPostsItem> | null>(null)
const deptTreeRef = ref<InstanceType<typeof ElTree> | null>(null)
const queryItems = ref<UserQuery>({})
const selectedDeptId = ref<number | undefined>(undefined)
const deptFilterText = ref('')
const togglingUserId = ref<number | null>(null)
const selectedUsers = ref<UserWithPostsItem[]>([])
const batchLoading = ref(false)
const exporting = ref(false)
const importDialogVisible = ref(false)

const resetPwdInputVisible = ref(false)
const resetPwdSubmitting = ref(false)
const resetPwdTarget = ref<UserWithPostsItem | null>(null)
const resetPwdFormRef = ref<FormInstance | null>(null)
const resetPwdForm = reactive({
  new_password: '',
})

const resetPwdDialogVisible = ref(false)
const resetPwdUsername = ref('')
const resetPwdValue = ref('')

const roleOptions = ref<RoleItem[]>([])
const postOptions = ref<PostItem[]>([])
const deptOptions = ref<DeptItem[]>([])

const extraParams = computed(() => ({
  dept_id: selectedDeptId.value,
}))

const configurableColumns = computed(() => [
  { key: 'username', label: t('views.user.username') },
  { key: 'nickname', label: t('views.user.nickname') },
  { key: 'email', label: t('views.user.email') },
  { key: 'phone', label: t('views.user.phone') },
  { key: 'sex', label: t('views.user.sex') },
  { key: 'roles', label: t('views.user.roles') },
  { key: 'posts', label: t('views.user.posts') },
  { key: 'dept', label: t('views.user.dept') },
  { key: 'is_superuser', label: t('views.user.isSuperuser') },
  { key: 'last_login', label: t('views.user.lastLogin') },
  { key: 'status', label: t('views.user.status') },
])

const {
  modalVisible,
  modalAction,
  modalTitle,
  modalLoading,
  modalForm,
  bindModalFormRef,
  handleAdd,
  handleEdit,
  handleSave,
  handleDelete,
} = useCrud<UserFormModel, UserFormModel, UserFormModel, { user_id: number }>({
  name: () => t('views.user.entityName'),
  initForm: () => ({
    username: '',
    nickname: '',
    alias: '',
    email: '',
    phone: '',
    sex: 0,
    password: '',
    confirmPassword: '',
    status: 0,
    is_superuser: false,
    role_ids: [],
    post_ids: [],
    dept_id: selectedDeptId.value,
    expire_at: null,
    remark: '',
  }),
  doCreate: (form) =>
    userApi.create({
      username: form.username.trim(),
      nickname: form.nickname.trim() || null,
      alias: form.alias.trim() || null,
      email: form.email.trim(),
      phone: form.phone.trim() || null,
      sex: form.sex,
      password: form.password,
      status: form.status,
      is_superuser: form.is_superuser,
      role_ids: form.role_ids,
      post_ids: form.post_ids,
      dept_id: form.dept_id ?? 0,
      expire_at: form.expire_at || null,
      remark: form.remark.trim() || null,
    }),
  doUpdate: (form) =>
    userApi.update({
      id: form.id!,
      username: form.username.trim(),
      nickname: form.nickname.trim() || null,
      alias: form.alias.trim() || null,
      email: form.email.trim(),
      phone: form.phone.trim() || null,
      sex: form.sex,
      status: form.status,
      is_superuser: form.is_superuser,
      role_ids: form.role_ids,
      post_ids: form.post_ids,
      dept_id: form.dept_id ?? 0,
      expire_at: form.expire_at || null,
      remark: form.remark.trim() || null,
    }),
  doDelete: userApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  username: [{ required: true, message: t('views.user.usernameRequired'), trigger: 'blur' }],
  email: [
    { required: true, message: t('views.user.emailRequired'), trigger: 'blur' },
    {
      trigger: 'blur',
      validator: (_rule, value: string, callback) => {
        if (!EMAIL_RE.test(value)) {
          callback(new Error(t('views.user.emailInvalid')))
          return
        }
        callback()
      },
    },
  ],
  password: [{ required: true, message: t('views.user.passwordRequired'), trigger: 'blur' }],
  confirmPassword: [
    { required: true, message: t('views.user.confirmPasswordRequired'), trigger: 'blur' },
    {
      trigger: ['blur', 'change'],
      validator: (_rule, value: string, callback) => {
        if (value !== modalForm.value.password) {
          callback(new Error(t('views.user.passwordMismatch')))
          return
        }
        callback()
      },
    },
  ],
  role_ids: [
    {
      type: 'array',
      required: true,
      message: t('views.user.rolesRequired'),
      trigger: 'change',
    },
  ],
}))

const resetPwdFormRules = computed<FormRules>(() => ({
  new_password: [
    {
      trigger: 'blur',
      validator: (_rule, value: string, callback) => {
        const trimmed = value.trim()
        if (trimmed && (trimmed.length < 6 || trimmed.length > 128)) {
          callback(new Error(t('views.user.resetPasswordLengthError')))
          return
        }
        callback()
      },
    },
  ],
}))

function handleOpenAdd(): void {
  handleAdd({
    dept_id: selectedDeptId.value,
  })
}

function handleOpenEdit(row: UserWithPostsItem): void {
  handleEdit({
    id: row.id,
    username: row.username,
    nickname: row.nickname ?? '',
    alias: row.alias ?? '',
    email: row.email,
    phone: row.phone ?? '',
    sex: row.sex ?? 0,
    status: row.status,
    is_superuser: row.is_superuser,
    role_ids: row.roles.map((r) => r.id),
    post_ids: row.post_ids ?? (row.posts ?? []).map((p) => p.id),
    dept_id: row.dept?.id,
    expire_at: row.expire_at ?? null,
    remark: row.remark ?? '',
  })
}

function handleSelectionChange(rows: UserWithPostsItem[]): void {
  selectedUsers.value = rows
}

async function handleBatchStatus(status: 0 | 1): Promise<void> {
  const userIds = selectedUsers.value.map((u) => u.id)
  if (userIds.length === 0) return
  if (userStore.userId && userIds.includes(userStore.userId)) {
    feedback.message.error(t('views.user.batchSelfError'))
    return
  }

  const confirmMsg =
    status === 0
      ? t('views.user.batchEnableConfirm', { count: userIds.length })
      : t('views.user.batchDisableConfirm', { count: userIds.length })
  await feedback.confirm(confirmMsg)

  batchLoading.value = true
  try {
    const res = await userApi.batchStatus({ user_ids: userIds, status })
    feedback.message.success(
      res.msg || t('views.user.batchStatusSuccess', { count: res.data.updated_count }),
    )
    await tableRef.value?.reload()
  } finally {
    batchLoading.value = false
  }
}

async function handleBatchDelete(): Promise<void> {
  const userIds = selectedUsers.value.map((u) => u.id)
  if (userIds.length === 0) return
  if (userStore.userId && userIds.includes(userStore.userId)) {
    feedback.message.error(t('views.user.batchSelfError'))
    return
  }

  await feedback.confirm(t('views.user.batchDeleteConfirm', { count: userIds.length }))

  batchLoading.value = true
  try {
    const res = await userApi.batchDelete({ user_ids: userIds })
    feedback.message.success(
      res.msg || t('views.user.batchDeleteSuccess', { count: res.data.deleted_count }),
    )
    await tableRef.value?.handleSearch()
  } finally {
    batchLoading.value = false
  }
}

async function handleExportUsers(): Promise<void> {
  exporting.value = true
  try {
    const blob = await userApi.exportUsers({
      ...queryItems.value,
      dept_id: selectedDeptId.value,
    })
    triggerBlobDownload(blob, 'users.csv')
    feedback.message.success(t('views.user.exportSuccess'))
  } catch (err) {
    const message = err instanceof Error ? err.message : t('views.user.exportFailed')
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

async function handleToggleStatus(row: UserWithPostsItem): Promise<void> {
  if (userStore.userId === row.id) {
    feedback.message.error(t('views.user.disableSelfError'))
    return
  }

  const prevStatus = row.status
  const nextStatus = prevStatus === 0 ? 1 : 0
  row.status = nextStatus
  togglingUserId.value = row.id
  try {
    const res = await userApi.update({
      id: row.id,
      status: nextStatus,
    })
    feedback.message.success(
      res.msg || (nextStatus === 0 ? t('views.user.enableUserSuccess') : t('views.user.disableUserSuccess')),
    )
    await tableRef.value?.reload()
  } catch {
    row.status = prevStatus
  } finally {
    togglingUserId.value = null
  }
}

function openResetPasswordDialog(row: UserWithPostsItem): void {
  resetPwdTarget.value = row
  resetPwdForm.new_password = ''
  resetPwdInputVisible.value = true
}

async function submitResetPassword(): Promise<void> {
  const target = resetPwdTarget.value
  if (!target) return
  const formEl = resetPwdFormRef.value
  if (formEl) {
    const valid = await formEl
      .validate()
      .then(() => true)
      .catch(() => false)
    if (!valid) return
  }

  const trimmed = resetPwdForm.new_password.trim()
  resetPwdSubmitting.value = true
  try {
    const res = await userApi.resetPassword({
      user_id: target.id,
      new_password: trimmed || undefined,
    })
    resetPwdInputVisible.value = false
    resetPwdUsername.value = target.username
    resetPwdValue.value = res.data.new_password
    resetPwdDialogVisible.value = true
    await tableRef.value?.reload()
  } finally {
    resetPwdSubmitting.value = false
  }
}

async function copyResetPassword(): Promise<void> {
  if (!resetPwdValue.value) return
  await navigator.clipboard.writeText(resetPwdValue.value)
  feedback.message.success(t('common.copySuccess'))
}

function filterDeptNode(value: string, data: TreeNodeData): boolean {
  if (!value) return true
  const node = data as DeptItem
  return node.name.toLowerCase().includes(value.toLowerCase())
}

async function handleDeptNodeClick(data: DeptItem): Promise<void> {
  if (selectedDeptId.value === data.id) {
    await clearDeptFilter()
    return
  }
  selectedDeptId.value = data.id
  await nextTick()
  await tableRef.value?.handleSearch()
}

async function clearDeptFilter(): Promise<void> {
  selectedDeptId.value = undefined
  deptTreeRef.value?.setCurrentKey(undefined)
  await nextTick()
  await tableRef.value?.handleSearch()
}

watch(deptFilterText, (val) => {
  deptTreeRef.value?.filter(val)
})

let unsubscribeUserMutated: (() => void) | null = null

onMounted(async () => {
  unsubscribeUserMutated = onDomainMutated('user', () => {
    void tableRef.value?.reload()
  })
  void tableRef.value?.handleSearch()
  const [rolesRes, postsRes, deptsRes] = await Promise.all([
    roleApi.getList({ page: 1, page_size: 9999 }),
    postApi.getAll(),
    deptApi.getList(),
  ])
  roleOptions.value = rolesRes.data
  postOptions.value = postsRes.data
  deptOptions.value = deptsRes.data
})

onUnmounted(() => {
  unsubscribeUserMutated?.()
  unsubscribeUserMutated = null
})
</script>
