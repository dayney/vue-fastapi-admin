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
      <div class="min-w-0 flex-1">
        <CrudTable
          ref="tableRef"
          v-model:query-items="queryItems"
          :extra-params="extraParams"
          :get-data="userApi.getList"
        >
          <template #queryBar>
            <el-input
              v-model="queryItems.username"
              clearable
              class="w-48!"
              :placeholder="t('views.user.usernamePlaceholder')"
            />
            <el-input
              v-model="queryItems.email"
              clearable
              class="w-48!"
              :placeholder="t('views.user.emailPlaceholder')"
            />
          </template>

          <el-table-column prop="username" :label="t('views.user.username')" min-width="110" show-overflow-tooltip />
          <el-table-column prop="email" :label="t('views.user.email')" min-width="160" show-overflow-tooltip />
          <el-table-column :label="t('views.user.roles')" min-width="150">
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
          <el-table-column :label="t('views.user.dept')" min-width="110" show-overflow-tooltip>
            <template #default="{ row }">
              {{ row.dept?.name || '-' }}
            </template>
          </el-table-column>
          <el-table-column :label="t('views.user.isSuperuser')" width="95" align="center">
            <template #default="{ row }">
              <el-tag :type="row.is_superuser ? 'warning' : 'info'" size="small">
                {{ row.is_superuser ? t('common.yes') : t('common.no') }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('views.user.lastLogin')" min-width="160" align="center">
            <template #default="{ row }">
              {{ formatDateTime(row.last_login) }}
            </template>
          </el-table-column>
          <el-table-column :label="t('views.user.disabled')" width="85" align="center">
            <template #default="{ row }">
              <el-switch
                :model-value="row.is_active"
                :active-value="false"
                :inactive-value="true"
                :loading="togglingUserId === row.id"
                :disabled="!hasPerm('system:user:update')"
                @change="handleToggleDisable(row as UserItem)"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="210" align="center" fixed="right">
            <template #default="{ row }">
              <el-button
                v-if="hasPerm('system:user:update')"
                type="primary"
                link
                @click="handleOpenEdit(row as UserItem)"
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
              <el-popconfirm
                v-if="!row.is_superuser && hasPerm('system:user:reset_password')"
                :title="t('views.user.resetPasswordConfirm')"
                @confirm="handleResetPassword(row.id)"
              >
                <template #reference>
                  <el-button type="warning" link>
                    {{ t('views.user.resetPassword') }}
                  </el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </CrudTable>
      </div>
    </div>

    <CrudDialog
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="105px"
      >
        <el-form-item :label="t('views.user.username')" prop="username">
          <el-input v-model="modalForm.username" clearable :placeholder="t('views.user.usernamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.user.email')" prop="email">
          <el-input v-model="modalForm.email" clearable :placeholder="t('views.user.emailPlaceholder')" />
        </el-form-item>
        <el-form-item v-if="modalAction === 'add'" :label="t('views.user.password')" prop="password">
          <el-input
            v-model="modalForm.password"
            type="password"
            show-password
            clearable
            :placeholder="t('views.user.passwordPlaceholder')"
          />
        </el-form-item>
        <el-form-item v-if="modalAction === 'add'" :label="t('views.user.confirmPassword')" prop="confirmPassword">
          <el-input
            v-model="modalForm.confirmPassword"
            type="password"
            show-password
            clearable
            :placeholder="t('views.user.confirmPasswordPlaceholder')"
          />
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
        <el-form-item :label="t('views.user.isSuperuser')" prop="is_superuser">
          <el-switch
            :model-value="modalForm.is_superuser"
            @change="(val) => (modalForm.is_superuser = Boolean(val))"
          />
        </el-form-item>
        <el-form-item :label="t('views.user.disabled')" prop="is_active">
          <el-switch
            :model-value="modalForm.is_active"
            :active-value="false"
            :inactive-value="true"
            @change="(val) => (modalForm.is_active = Boolean(val))"
          />
        </el-form-item>
        <el-form-item :label="t('views.user.dept')" prop="dept_id">
          <AppTreeSelect
            v-model="modalForm.dept_id"
            :data="deptOptions"
            clearable
            :placeholder="t('views.user.selectDept')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { ElTree, FormRules } from 'element-plus'
import type { TreeNodeData } from 'element-plus/es/components/tree/src/tree.type'
import { useI18n } from 'vue-i18n'
import { deptApi, roleApi, userApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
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
  UserCreatePayload,
  UserItem,
  UserQuery,
  UserUpdatePayload,
} from '@/types/system'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '用户管理' })

interface UserFormModel {
  id?: number
  username: string
  email: string
  password: string
  confirmPassword: string
  is_active: boolean
  is_superuser: boolean
  role_ids: number[]
  dept_id: number | undefined
}

const EMAIL_RE = /^[a-zA-Z0-9._-]+@[a-zA-Z0-9_-]+(\.[a-zA-Z0-9_-]+)+$/

const { t } = useI18n()
const { hasPerm } = usePermission()
const userStore = useUserStore()

const tableRef = ref<CrudTableExpose<UserItem> | null>(null)
const deptTreeRef = ref<InstanceType<typeof ElTree> | null>(null)
const queryItems = ref<UserQuery>({})
const selectedDeptId = ref<number | undefined>(undefined)
const deptFilterText = ref('')
const togglingUserId = ref<number | null>(null)

const roleOptions = ref<RoleItem[]>([])
const deptOptions = ref<DeptItem[]>([])

const extraParams = computed(() => ({
  dept_id: selectedDeptId.value,
}))

// ⚠️ [Bug Fix] 原逻辑点击部门树直接覆写 tableData 破坏分页，且 role_ids 表单校验键名写错成 roles
// 修复：部门点击改为驱动 extraParams.dept_id 走统一分页查询，表单校验规则对齐 prop="role_ids"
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
} = useCrud<UserFormModel, UserCreatePayload, UserUpdatePayload, { user_id: number }>({
  name: () => t('views.user.entityName'),
  initForm: () => ({
    username: '',
    email: '',
    password: '',
    confirmPassword: '',
    is_active: true,
    is_superuser: false,
    role_ids: [],
    dept_id: selectedDeptId.value,
  }),
  doCreate: (form) =>
    userApi.create({
      username: form.username.trim(),
      email: form.email.trim(),
      password: form.password,
      is_active: form.is_active,
      is_superuser: form.is_superuser,
      role_ids: form.role_ids,
      dept_id: form.dept_id ?? 0,
    }),
  doUpdate: (form) =>
    userApi.update({
      id: form.id!,
      username: form.username.trim(),
      email: form.email.trim(),
      is_active: form.is_active,
      is_superuser: form.is_superuser,
      role_ids: form.role_ids,
      dept_id: form.dept_id ?? 0,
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

function handleOpenAdd(): void {
  handleAdd({
    dept_id: selectedDeptId.value,
  })
}

function handleOpenEdit(row: UserItem): void {
  handleEdit({
    id: row.id,
    username: row.username,
    email: row.email,
    is_active: row.is_active,
    is_superuser: row.is_superuser,
    role_ids: row.roles.map((r) => r.id),
    dept_id: row.dept?.id,
  })
}

async function handleToggleDisable(row: UserItem): Promise<void> {
  if (userStore.userId === row.id) {
    feedback.message.error(t('views.user.disableSelfError'))
    return
  }

  const nextActive = !row.is_active
  row.is_active = nextActive
  togglingUserId.value = row.id
  try {
    const res = await userApi.update({
      id: row.id,
      username: row.username,
      email: row.email,
      is_active: nextActive,
      is_superuser: row.is_superuser,
      role_ids: row.roles.map((r) => r.id),
      dept_id: row.dept?.id ?? 0,
    })
    feedback.message.success(
      res.msg || (nextActive ? t('views.user.enableUserSuccess') : t('views.user.disableUserSuccess')),
    )
    await tableRef.value?.reload()
  } catch {
    row.is_active = !nextActive
  } finally {
    togglingUserId.value = null
  }
}

async function handleResetPassword(userId: number): Promise<void> {
  const res = await userApi.resetPassword({ user_id: userId })
  feedback.message.success(res.msg || t('views.user.resetPasswordSuccess'))
  await tableRef.value?.reload()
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

onMounted(async () => {
  void tableRef.value?.handleSearch()
  const [rolesRes, deptsRes] = await Promise.all([
    roleApi.getList({ page: 1, page_size: 9999 }),
    deptApi.getList(),
  ])
  roleOptions.value = rolesRes.data
  deptOptions.value = deptsRes.data
})
</script>
