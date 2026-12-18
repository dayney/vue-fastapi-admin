<template>
  <PageContainer>
    <template #header>
      <div class="flex w-full flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-3">
          <el-button @click="router.push('/system/role')">
            <AppIcon icon="material-symbols:arrow-back" size="sm" class="mr-1" />
            {{ t('views.roleAuthorize.backToList') }}
          </el-button>
          <div>
            <h1 class="text-title font-semibold text-fg">{{ t('views.roleAuthorize.title') }}</h1>
            <p class="text-caption text-fg-secondary">
              {{ t('views.roleAuthorize.subtitle', { name: roleInfo.name || '...' }) }}
            </p>
          </div>
        </div>

        <div v-if="activeTab === 'menu' || activeTab === 'api'" class="flex items-center gap-2">
          <el-button :disabled="loading || saving" @click="loadData">
            {{ t('common.reset') }}
          </el-button>
          <el-button
            v-permission="'system:role:authorize'"
            type="primary"
            :loading="saving"
            @click="handleSave"
          >
            {{ t('views.roleAuthorize.savePermissions') }}
          </el-button>
        </div>
      </div>
    </template>

    <div v-loading="loading" class="rounded-xl border border-default bg-surface p-5 shadow-card">
      <el-empty
        v-if="!loading && visibleTabs.length === 0"
        :description="t('views.roleAuthorize.noTabPermission')"
      />

      <el-tabs v-else v-model="activeTab">
        <el-tab-pane
          v-for="tab in visibleTabs"
          :key="tab.name"
          :name="tab.name"
          :label="t(tab.labelKey)"
        >
          <!-- 页签 1：菜单与控件权限矩阵 -->
          <template v-if="tab.name === 'menu'">
            <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
              <el-input
                v-model="searchKeyword"
                clearable
                class="max-w-sm"
                :placeholder="t('views.roleAuthorize.searchMenuPlaceholder')"
              >
                <template #prefix>
                  <AppIcon icon="mdi:magnify" size="sm" class="text-fg-muted" />
                </template>
              </el-input>
            </div>

            <el-empty
              v-if="filteredMatrixGroups.length === 0"
              :description="t('views.roleAuthorize.noMatchedMenus')"
            />

            <div v-else class="space-y-4">
              <section
                v-for="group in filteredMatrixGroups"
                :key="group.key"
                class="overflow-hidden rounded-xl border border-default bg-surface"
              >
                <!-- 分组头 -->
                <div class="flex items-center justify-between border-b border-default bg-subtle px-4 py-3">
                  <div v-if="group.catalog" class="flex items-center gap-2">
                    <el-checkbox
                      :model-value="isChecked(group.catalog.id)"
                      :indeterminate="!isChecked(group.catalog.id) && isCatalogIndeterminate(group.catalog.id)"
                      @change="(val) => toggleCatalog(group.catalog!, Boolean(val))"
                    >
                      <span class="font-semibold text-fg">{{ group.catalog.name }}</span>
                    </el-checkbox>
                    <el-tag v-if="!isMenuEnabled(group.catalog)" type="danger" size="small">
                      {{ t('views.roleAuthorize.disabledTag') }}
                    </el-tag>
                  </div>
                  <span v-else class="font-semibold text-fg">
                    {{ t('views.roleAuthorize.standaloneGroup') }}
                  </span>
                </div>

                <!-- 栅格表头 -->
                <div class="hidden grid-cols-12 border-b border-border-subtle bg-canvas px-4 py-2 text-caption font-medium text-fg-secondary md:grid">
                  <div class="col-span-3">{{ t('views.roleAuthorize.menuCol') }}</div>
                  <div class="col-span-5">{{ t('views.roleAuthorize.buttonsCol') }}</div>
                  <div class="col-span-4">{{ t('views.roleAuthorize.tabsCol') }}</div>
                </div>

                <!-- 页面行 -->
                <div class="divide-y divide-border-subtle">
                  <div
                    v-for="page in group.pages"
                    :key="page.id"
                    class="grid grid-cols-1 gap-4 px-4 py-3.5 md:grid-cols-12 md:items-start"
                  >
                    <!-- 第 1 列：菜单页面 -->
                    <div class="space-y-1.5 md:col-span-3">
                      <div class="flex flex-wrap items-center gap-2">
                        <el-checkbox
                          :model-value="isChecked(page.id)"
                          @change="(val) => togglePage(page, Boolean(val))"
                        >
                          <span class="font-medium text-fg">{{ page.name }}</span>
                        </el-checkbox>
                        <el-tag v-if="!isMenuEnabled(page)" type="danger" size="small">
                          {{ t('views.roleAuthorize.disabledTag') }}
                        </el-tag>
                      </div>
                      <p v-if="page.breadcrumb" class="pl-6 text-caption text-fg-muted">
                        {{ page.breadcrumb }}
                      </p>
                      <div
                        v-if="page.buttons.some((b) => isMenuEnabled(b)) || page.tabs.some((tabItem) => isMenuEnabled(tabItem))"
                        class="pl-6"
                      >
                        <el-button
                          type="primary"
                          link
                          @click="toggleAllActiveControls(page, !isPageControlsAllChecked(page))"
                        >
                          {{
                            isPageControlsAllChecked(page)
                              ? t('views.roleAuthorize.clearAllControls')
                              : t('views.roleAuthorize.selectAllControls')
                          }}
                        </el-button>
                      </div>
                    </div>

                    <!-- 第 2 列：操作按钮 -->
                    <div class="md:col-span-5">
                      <span v-if="page.buttons.length === 0" class="text-caption text-fg-muted">—</span>
                      <div v-else class="flex flex-wrap gap-x-4 gap-y-2">
                        <div
                          v-for="btn in page.buttons"
                          :key="btn.id"
                          class="flex items-center gap-1.5"
                        >
                          <el-checkbox
                            :model-value="isChecked(btn.id)"
                            :disabled="!isMenuEnabled(btn)"
                            @change="(val) => toggleControl(btn, Boolean(val))"
                          >
                            <span :class="!isMenuEnabled(btn) ? 'text-fg-muted line-through' : 'text-fg'">
                              {{ btn.name }}
                            </span>
                          </el-checkbox>
                          <el-tag v-if="!isMenuEnabled(btn)" type="danger" size="small">
                            {{ t('views.roleAuthorize.disabledTag') }}
                          </el-tag>
                        </div>
                      </div>
                    </div>

                    <!-- 第 3 列：Tab 页签 -->
                    <div class="md:col-span-4">
                      <span v-if="page.tabs.length === 0" class="text-caption text-fg-muted">—</span>
                      <div v-else class="flex flex-wrap gap-x-4 gap-y-2">
                        <div
                          v-for="tabItem in page.tabs"
                          :key="tabItem.id"
                          class="flex items-center gap-1.5"
                        >
                          <el-checkbox
                            :model-value="isChecked(tabItem.id)"
                            :disabled="!isMenuEnabled(tabItem)"
                            @change="(val) => toggleControl(tabItem, Boolean(val))"
                          >
                            <span :class="!isMenuEnabled(tabItem) ? 'text-fg-muted line-through' : 'text-fg'">
                              {{ tabItem.name }}
                            </span>
                          </el-checkbox>
                          <el-tag v-if="!isMenuEnabled(tabItem)" type="danger" size="small">
                            {{ t('views.roleAuthorize.disabledTag') }}
                          </el-tag>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </section>
            </div>
          </template>

          <!-- 页签 2：接口权限树 -->
          <template v-else-if="tab.name === 'api'">
            <div class="mb-4">
              <el-input
                v-model="apiPattern"
                clearable
                class="max-w-sm"
                :placeholder="t('views.roleAuthorize.searchApiPlaceholder')"
              >
                <template #prefix>
                  <AppIcon icon="mdi:magnify" size="sm" class="text-fg-muted" />
                </template>
              </el-input>
            </div>

            <el-tree
              :ref="bindApiTreeRef"
              :data="apiTreeOptions"
              node-key="unique_id"
              :props="{ label: 'summary', children: 'children' }"
              :default-checked-keys="checkedApiKeys"
              :filter-node-method="filterApiNode"
              show-checkbox
              default-expand-all
              @check="handleApiTreeCheck"
            >
              <template #default="{ data }">
                <div class="flex items-center gap-2 text-body">
                  <span>{{ data.summary }}</span>
                  <code v-if="data.method" class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">
                    {{ data.method }} {{ data.path }}
                  </code>
                </div>
              </template>
            </el-tree>
          </template>

          <!-- 页签 3：数据权限配置 -->
          <template v-else-if="tab.name === 'dataScope'">
            <div class="max-w-3xl space-y-5">
              <el-alert
                type="info"
                :closable="false"
                show-icon
                :title="t('views.roleAuthorize.dataScopeHint')"
              />

              <el-form label-width="110px">
                <el-form-item :label="t('views.roleAuthorize.dataScopeLabel')">
                  <DictRadio
                    v-model="dataScopeForm.data_scope"
                    dict-type="system_data_scope"
                    value-type="number"
                  />
                </el-form-item>

                <el-form-item
                  v-if="dataScopeForm.data_scope === 2"
                  :label="t('views.roleAuthorize.customDeptsLabel')"
                >
                  <div class="w-full rounded-xl border border-default bg-canvas p-4">
                    <div class="mb-3 flex items-center justify-between border-b border-border-subtle pb-2">
                      <span class="text-caption text-fg-secondary">
                        {{ t('views.roleAuthorize.customDeptsLabel') }}
                      </span>
                      <div class="flex items-center gap-2">
                        <el-button type="primary" link @click="selectAllDepts">
                          {{ t('views.roleAuthorize.selectAllDepts') }}
                        </el-button>
                        <el-button type="info" link @click="clearSelectedDepts">
                          {{ t('views.roleAuthorize.clearDepts') }}
                        </el-button>
                      </div>
                    </div>

                    <el-empty
                      v-if="deptTreeOptions.length === 0"
                      :description="t('views.roleAuthorize.customDeptsEmpty')"
                      :image-size="48"
                    />
                    <el-tree
                      v-else
                      :ref="bindDeptTreeRef"
                      :data="deptTreeOptions"
                      node-key="id"
                      :props="{ label: 'name', children: 'children' }"
                      :default-checked-keys="dataScopeForm.data_scope_dept_ids"
                      show-checkbox
                      check-strictly
                      default-expand-all
                      @check="handleDeptTreeCheck"
                    />
                  </div>
                </el-form-item>

                <el-form-item>
                  <el-button
                    v-permission="'system:role:authorize'"
                    type="primary"
                    :loading="savingDataScope"
                    @click="handleSaveDataScope"
                  >
                    {{ t('views.roleAuthorize.saveDataScope') }}
                  </el-button>
                </el-form-item>
              </el-form>
            </div>
          </template>

          <!-- 页签 4：角色成员管理 -->
          <template v-else-if="tab.name === 'members'">
            <div class="space-y-4">
              <div class="flex flex-wrap items-center justify-between gap-3">
                <div class="flex flex-wrap items-center gap-2">
                  <el-button
                    v-permission="'system:role:authorize'"
                    type="primary"
                    @click="openAddMembersDialog"
                  >
                    <AppIcon icon="material-symbols:person-add" size="sm" class="mr-1.5" />
                    {{ t('views.roleAuthorize.addMembers') }}
                  </el-button>
                  <el-button
                    v-permission="'system:role:authorize'"
                    type="danger"
                    plain
                    :disabled="selectedMemberIds.length === 0 || memberActionLoading"
                    @click="handleBatchRemoveMembers"
                  >
                    {{ t('views.roleAuthorize.batchRemoveMembers') }}
                  </el-button>
                </div>
              </div>

              <CrudTable
                :ref="bindMembersTableRef"
                v-model:query-items="memberQuery"
                :extra-params="memberExtraParams"
                :get-data="fetchRoleMembers"
                @selection-change="handleMemberSelectionChange"
              >
                <template #queryBar>
                  <el-input
                    v-model="memberQuery.username"
                    clearable
                    class="w-48!"
                    :placeholder="t('views.roleAuthorize.memberUsernamePlaceholder')"
                  />
                  <DictSelect
                    v-model="memberQuery.status"
                    dict-type="common_status"
                    value-type="number"
                    class="w-36!"
                    :placeholder="t('views.roleAuthorize.memberStatusPlaceholder')"
                  />
                </template>

                <el-table-column type="selection" width="48" align="center" />
                <el-table-column prop="username" :label="t('views.roleAuthorize.memberUsername')" min-width="130" />
                <el-table-column :label="t('views.roleAuthorize.memberNickname')" min-width="130" show-overflow-tooltip>
                  <template #default="{ row }">
                    {{ row.nickname || row.alias || '-' }}
                  </template>
                </el-table-column>
                <el-table-column :label="t('views.roleAuthorize.memberDept')" min-width="130" show-overflow-tooltip>
                  <template #default="{ row }">
                    {{ row.dept?.name || '-' }}
                  </template>
                </el-table-column>
                <el-table-column prop="email" :label="t('views.roleAuthorize.memberEmail')" min-width="170" show-overflow-tooltip />
                <el-table-column :label="t('views.roleAuthorize.memberStatus')" width="95" align="center">
                  <template #default="{ row }">
                    <DictTag dict-type="common_status" :value="row.status" />
                  </template>
                </el-table-column>
                <el-table-column :label="t('views.roleAuthorize.memberCreatedAt')" min-width="165" align="center">
                  <template #default="{ row }">
                    {{ formatDateTime(row.created_at) }}
                  </template>
                </el-table-column>
                <el-table-column :label="t('common.actions')" width="100" align="center" fixed="right">
                  <template #default="{ row }">
                    <el-popconfirm
                      v-if="hasPerm('system:role:authorize')"
                      :title="t('views.roleAuthorize.removeMemberConfirm')"
                      @confirm="handleRemoveSingleMember(row.id)"
                    >
                      <template #reference>
                        <el-button type="danger" link>
                          {{ t('views.roleAuthorize.removeMember') }}
                        </el-button>
                      </template>
                    </el-popconfirm>
                  </template>
                </el-table-column>
              </CrudTable>
            </div>
          </template>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 添加角色成员弹窗 -->
    <CrudDialog
      v-model:visible="addMembersDialogVisible"
      :title="t('views.roleAuthorize.addMembersDialogTitle', { name: roleInfo.name || '...' })"
      :loading="addingMembers"
      width="720px"
    >
      <div class="space-y-4">
        <div class="flex items-center gap-2" @keyup.enter="loadCandidateUsers(1)">
          <el-input
            v-model="candidateSearchKeyword"
            clearable
            class="max-w-xs"
            :placeholder="t('views.roleAuthorize.searchUserPlaceholder')"
          >
            <template #prefix>
              <AppIcon icon="mdi:magnify" size="sm" class="text-fg-muted" />
            </template>
          </el-input>
          <el-button type="primary" @click="loadCandidateUsers(1)">
            {{ t('common.search') }}
          </el-button>
        </div>

        <el-table
          v-loading="candidateLoading"
          :data="candidateUsers"
          border
          max-height="360"
          class="w-full"
          @selection-change="handleCandidateSelectionChange"
        >
          <el-table-column type="selection" width="48" align="center" />
          <el-table-column prop="username" :label="t('views.roleAuthorize.memberUsername')" min-width="120" />
          <el-table-column :label="t('views.roleAuthorize.memberNickname')" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">
              {{ row.nickname || row.alias || '-' }}
            </template>
          </el-table-column>
          <el-table-column :label="t('views.roleAuthorize.memberDept')" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">
              {{ row.dept?.name || '-' }}
            </template>
          </el-table-column>
          <el-table-column prop="email" :label="t('views.roleAuthorize.memberEmail')" min-width="160" show-overflow-tooltip />
          <el-table-column :label="t('views.roleAuthorize.memberStatus')" width="90" align="center">
            <template #default="{ row }">
              <DictTag dict-type="common_status" :value="row.status" />
            </template>
          </el-table-column>
        </el-table>

        <div class="flex justify-end">
          <el-pagination
            v-model:current-page="candidatePage"
            v-model:page-size="candidatePageSize"
            :total="candidateTotal"
            background
            layout="total, prev, pager, next"
            @current-change="loadCandidateUsers"
          />
        </div>
      </div>

      <template #footer>
        <el-button @click="addMembersDialogVisible = false">
          {{ t('common.cancel') }}
        </el-button>
        <el-button
          type="primary"
          :loading="addingMembers"
          :disabled="selectedCandidateIds.length === 0"
          @click="submitAddMembers"
        >
          {{ t('views.roleAuthorize.confirmAddMembers', { count: selectedCandidateIds.length }) }}
        </el-button>
      </template>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElLoading, type ElTree } from 'element-plus'
import type { TreeNodeData } from 'element-plus/es/components/tree/src/tree.type'
import { useI18n } from 'vue-i18n'
import { apiManageApi, deptApi, menuApi } from '@/api'
import { roleApi, type RoleMemberItem, type RoleMembersQuery } from '@/api/role'
import { userApi, type UserWithPostsItem } from '@/api/user'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type { ApiItem, DeptItem, MenuItem } from '@/types/system'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'
import { AUTHORIZE_TABS } from './constants'

defineOptions({ name: 'RoleAuthorize' })

const vLoading = ElLoading.directive

interface MatrixPageItem extends MenuItem {
  breadcrumb: string
  buttons: MenuItem[]
  tabs: MenuItem[]
}

interface MatrixGroup {
  key: string
  catalog: MenuItem | null
  pages: MatrixPageItem[]
}

interface ApiTreeNode {
  unique_id: string
  path: string
  summary: string
  method?: string
  children?: ApiTreeNode[]
}

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const { hasPerm, filterPermTabs } = usePermission()

const loading = ref(false)
const saving = ref(false)
const savingDataScope = ref(false)
const searchKeyword = ref('')
const apiPattern = ref('')

const roleInfo = ref({
  id: 0,
  name: '',
  desc: '',
})

const rawMenuTree = ref<MenuItem[]>([])
const allApis = ref<ApiItem[]>([])
const apiTreeOptions = ref<ApiTreeNode[]>([])
const apiTreeRef = ref<InstanceType<typeof ElTree> | null>(null)

const deptTreeOptions = ref<DeptItem[]>([])
const deptTreeRef = ref<InstanceType<typeof ElTree> | null>(null)
const dataScopeForm = reactive<{
  data_scope: number
  data_scope_dept_ids: number[]
}>({
  data_scope: 1,
  data_scope_dept_ids: [],
})

const membersTableRef = ref<CrudTableExpose<RoleMemberItem> | null>(null)
const memberQuery = ref<Omit<RoleMembersQuery, 'role_id'>>({})
const selectedMemberIds = ref<number[]>([])
const memberActionLoading = ref(false)

const addMembersDialogVisible = ref(false)
const candidateLoading = ref(false)
const addingMembers = ref(false)
const candidateSearchKeyword = ref('')
const candidateUsers = ref<UserWithPostsItem[]>([])
const candidatePage = ref(1)
const candidatePageSize = ref(10)
const candidateTotal = ref(0)
const selectedCandidateIds = ref<number[]>([])

const checkedMenuIds = ref<Set<number>>(new Set())
const checkedApiKeys = ref<string[]>([])

const ancestorMap = ref<Map<number, number[]>>(new Map())
const descendantMap = ref<Map<number, number[]>>(new Map())

const visibleTabs = computed(() => filterPermTabs(AUTHORIZE_TABS))
const activeTab = ref<string | number>(visibleTabs.value[0]?.name ?? '')

const memberExtraParams = computed(() => ({
  role_id: roleInfo.value.id,
}))

// ⚠️ [Bug Fix] 修复老代码使用已废弃的 item.is_active（恒为 undefined）导致所有菜单与控件被判定为“已停用”且禁用勾选的 Bug
// 原因：后端 Menu 模型已统一返回 status（0=正常/启用，1=停用），不再返回 is_active 字段
// 修复：统一通过 status === 0 判断菜单/控件是否处于启用状态
function isMenuEnabled(item: MenuItem): boolean {
  return item.status === 0
}

function bindApiTreeRef(el: unknown): void {
  apiTreeRef.value = (el as InstanceType<typeof ElTree> | null) ?? null
}

function bindDeptTreeRef(el: unknown): void {
  deptTreeRef.value = (el as InstanceType<typeof ElTree> | null) ?? null
}

function bindMembersTableRef(el: unknown): void {
  membersTableRef.value = (el as CrudTableExpose<RoleMemberItem> | null) ?? null
}

watch(
  visibleTabs,
  (tabs) => {
    if (!tabs.some((tab) => tab.name === activeTab.value)) {
      activeTab.value = tabs[0]?.name ?? ''
    }
  },
  { immediate: true },
)

watch(apiPattern, (val) => {
  apiTreeRef.value?.filter(val)
})

watch(
  [() => dataScopeForm.data_scope, activeTab],
  async ([scope, tabName]) => {
    if (tabName === 'dataScope' && scope === 2) {
      await nextTick()
      deptTreeRef.value?.setCheckedKeys(dataScopeForm.data_scope_dept_ids, false)
    }
    if (tabName === 'members' && roleInfo.value.id > 0) {
      await nextTick()
      void membersTableRef.value?.handleSearch()
    }
  },
)

function buildMenuIndexes(tree: MenuItem[]): void {
  const nextAncestors = new Map<number, number[]>()
  const nextDescendants = new Map<number, number[]>()

  function walk(node: MenuItem, ancestors: number[]): number[] {
    nextAncestors.set(node.id, ancestors)
    const descendants: number[] = []
    for (const child of node.children ?? []) {
      descendants.push(child.id, ...walk(child, [...ancestors, node.id]))
    }
    nextDescendants.set(node.id, descendants)
    return descendants
  }

  for (const root of tree) {
    walk(root, [])
  }

  ancestorMap.value = nextAncestors
  descendantMap.value = nextDescendants
}

function buildApiTree(data: ApiItem[]): ApiTreeNode[] {
  const groupedData: Record<string, ApiTreeNode> = {}
  for (const item of data) {
    const tags = item.tags || 'Default'
    const pathParts = item.path.split('/')
    const groupPath = pathParts.slice(0, -1).join('/') || item.path
    const summary = tags.charAt(0).toUpperCase() + tags.slice(1)
    const uniqueId = item.method.toLowerCase() + item.path
    if (!groupedData[groupPath]) {
      groupedData[groupPath] = { unique_id: groupPath, path: groupPath, summary, children: [] }
    }
    groupedData[groupPath].children!.push({
      unique_id: uniqueId,
      path: item.path,
      method: item.method,
      summary: item.summary,
    })
  }
  return Object.values(groupedData)
}

function collectPagesInCatalog(catalogNode: MenuItem, breadcrumb: string[] = []): MatrixPageItem[] {
  const pages: MatrixPageItem[] = []
  for (const child of catalogNode.children ?? []) {
    if (child.menu_type === 'menu') {
      const controls = child.children ?? []
      pages.push({
        ...child,
        breadcrumb: breadcrumb.join(' / '),
        buttons: controls.filter((c) => c.menu_type === 'button'),
        tabs: controls.filter((c) => c.menu_type === 'tab'),
      })
    } else if (child.menu_type === 'catalog') {
      pages.push(...collectPagesInCatalog(child, [...breadcrumb, child.name]))
    }
  }
  return pages
}

const matrixGroups = computed<MatrixGroup[]>(() => {
  const groups: MatrixGroup[] = []
  const standalonePages: MatrixPageItem[] = []

  for (const root of rawMenuTree.value) {
    if (root.menu_type === 'catalog') {
      groups.push({
        key: `catalog-${root.id}`,
        catalog: root,
        pages: collectPagesInCatalog(root),
      })
    } else if (root.menu_type === 'menu') {
      const controls = root.children ?? []
      standalonePages.push({
        ...root,
        breadcrumb: '',
        buttons: controls.filter((c) => c.menu_type === 'button'),
        tabs: controls.filter((c) => c.menu_type === 'tab'),
      })
    }
  }

  if (standalonePages.length > 0) {
    groups.push({
      key: 'standalone',
      catalog: null,
      pages: standalonePages,
    })
  }
  return groups
})

const filteredMatrixGroups = computed<MatrixGroup[]>(() => {
  const kw = searchKeyword.value.trim().toLowerCase()
  if (!kw) return matrixGroups.value

  const result: MatrixGroup[] = []
  for (const group of matrixGroups.value) {
    if (group.catalog?.name.toLowerCase().includes(kw)) {
      result.push(group)
      continue
    }

    const matchedPages: MatrixPageItem[] = []
    for (const page of group.pages) {
      if (page.name.toLowerCase().includes(kw) || page.path.toLowerCase().includes(kw)) {
        matchedPages.push(page)
        continue
      }
      const matchedButtons = page.buttons.filter(
        (btn) => btn.name.toLowerCase().includes(kw) || btn.perms?.toLowerCase().includes(kw),
      )
      const matchedTabs = page.tabs.filter(
        (tab) => tab.name.toLowerCase().includes(kw) || tab.perms?.toLowerCase().includes(kw),
      )
      if (matchedButtons.length > 0 || matchedTabs.length > 0) {
        matchedPages.push({ ...page, buttons: matchedButtons, tabs: matchedTabs })
      }
    }

    if (matchedPages.length > 0) {
      result.push({ ...group, pages: matchedPages })
    }
  }
  return result
})

function isChecked(id: number): boolean {
  return checkedMenuIds.value.has(id)
}

function isCatalogIndeterminate(catalogId: number): boolean {
  const descendants = descendantMap.value.get(catalogId) ?? []
  if (descendants.length === 0) return false
  const checkedCount = descendants.filter((id) => checkedMenuIds.value.has(id)).length
  return checkedCount > 0 && checkedCount < descendants.length
}

function isPageControlsAllChecked(page: MatrixPageItem): boolean {
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => isMenuEnabled(ctrl))
  return (
    activeControls.length > 0 &&
    activeControls.every((ctrl) => checkedMenuIds.value.has(ctrl.id))
  )
}

function toggleCatalog(catalogNode: MenuItem, checked: boolean): void {
  const next = new Set(checkedMenuIds.value)
  const descendants = descendantMap.value.get(catalogNode.id) ?? []
  if (checked) {
    next.add(catalogNode.id)
    for (const ancId of ancestorMap.value.get(catalogNode.id) ?? []) {
      next.add(ancId)
    }
    for (const child of collectPagesInCatalog(catalogNode)) {
      if (isMenuEnabled(child)) {
        next.add(child.id)
        for (const ancId of ancestorMap.value.get(child.id) ?? []) {
          next.add(ancId)
        }
      }
    }
  } else {
    next.delete(catalogNode.id)
    for (const descId of descendants) {
      next.delete(descId)
    }
  }
  checkedMenuIds.value = next
}

function togglePage(page: MatrixPageItem, checked: boolean): void {
  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(page.id)
    for (const ancId of ancestorMap.value.get(page.id) ?? []) {
      next.add(ancId)
    }
  } else {
    next.delete(page.id)
    for (const descId of descendantMap.value.get(page.id) ?? []) {
      next.delete(descId)
    }
  }
  checkedMenuIds.value = next
}

function toggleControl(control: MenuItem, checked: boolean): void {
  if (!isMenuEnabled(control) && checked) return
  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(control.id)
    for (const ancId of ancestorMap.value.get(control.id) ?? []) {
      next.add(ancId)
    }
  } else {
    next.delete(control.id)
  }
  checkedMenuIds.value = next
}

function toggleAllActiveControls(page: MatrixPageItem, checked: boolean): void {
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => isMenuEnabled(ctrl))
  if (activeControls.length === 0) return

  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(page.id)
    for (const ancId of ancestorMap.value.get(page.id) ?? []) {
      next.add(ancId)
    }
    for (const ctrl of activeControls) {
      next.add(ctrl.id)
    }
  } else {
    for (const ctrl of activeControls) {
      next.delete(ctrl.id)
    }
  }
  checkedMenuIds.value = next
}

function filterApiNode(value: string, data: TreeNodeData): boolean {
  if (!value) return true
  const node = data as ApiTreeNode
  const q = value.toLowerCase()
  return node.summary.toLowerCase().includes(q) || node.path.toLowerCase().includes(q)
}

function handleApiTreeCheck(): void {
  if (!apiTreeRef.value) return
  checkedApiKeys.value = apiTreeRef.value.getCheckedKeys(true).map(String)
}

function collectAllDeptIds(nodes: DeptItem[]): number[] {
  const ids: number[] = []
  for (const node of nodes) {
    ids.push(node.id)
    if (node.children?.length) {
      ids.push(...collectAllDeptIds(node.children))
    }
  }
  return ids
}

function handleDeptTreeCheck(): void {
  if (!deptTreeRef.value) return
  dataScopeForm.data_scope_dept_ids = deptTreeRef.value.getCheckedKeys(false).map(Number)
}

function selectAllDepts(): void {
  const allIds = collectAllDeptIds(deptTreeOptions.value)
  dataScopeForm.data_scope_dept_ids = allIds
  deptTreeRef.value?.setCheckedKeys(allIds, false)
}

function clearSelectedDepts(): void {
  dataScopeForm.data_scope_dept_ids = []
  deptTreeRef.value?.setCheckedKeys([], false)
}

async function handleSaveDataScope(): Promise<void> {
  if (dataScopeForm.data_scope === 2 && dataScopeForm.data_scope_dept_ids.length === 0) {
    feedback.message.warning(t('views.roleAuthorize.customDeptsRequired'))
    return
  }

  savingDataScope.value = true
  try {
    const res = await roleApi.updateDataScope({
      role_id: roleInfo.value.id,
      data_scope: dataScopeForm.data_scope,
      data_scope_dept_ids: dataScopeForm.data_scope === 2 ? dataScopeForm.data_scope_dept_ids : null,
    })
    feedback.message.success(res.msg || t('views.roleAuthorize.saveDataScopeSuccess'))
  } finally {
    savingDataScope.value = false
  }
}

function fetchRoleMembers(params: RoleMembersQuery) {
  return roleApi.getMembers({
    ...params,
    role_id: roleInfo.value.id,
  })
}

function handleMemberSelectionChange(rows: RoleMemberItem[]): void {
  selectedMemberIds.value = rows.map((r) => r.id)
}

async function handleRemoveSingleMember(userId: number): Promise<void> {
  memberActionLoading.value = true
  try {
    const res = await roleApi.removeMembers({
      role_id: roleInfo.value.id,
      user_ids: [userId],
    })
    feedback.message.success(
      res.msg || t('views.roleAuthorize.removeMembersSuccess', { count: res.data.removed_count }),
    )
    await membersTableRef.value?.reload()
  } finally {
    memberActionLoading.value = false
  }
}

async function handleBatchRemoveMembers(): Promise<void> {
  if (selectedMemberIds.value.length === 0) return
  await feedback.confirm(
    t('views.roleAuthorize.batchRemoveMembersConfirm', { count: selectedMemberIds.value.length }),
  )

  memberActionLoading.value = true
  try {
    const res = await roleApi.removeMembers({
      role_id: roleInfo.value.id,
      user_ids: selectedMemberIds.value,
    })
    feedback.message.success(
      res.msg || t('views.roleAuthorize.removeMembersSuccess', { count: res.data.removed_count }),
    )
    await membersTableRef.value?.reload()
  } finally {
    memberActionLoading.value = false
  }
}

async function loadCandidateUsers(page = candidatePage.value): Promise<void> {
  candidatePage.value = page
  candidateLoading.value = true
  try {
    const res = await userApi.getList({
      page: candidatePage.value,
      page_size: candidatePageSize.value,
      username: candidateSearchKeyword.value.trim() || undefined,
    })
    candidateUsers.value = res.data
    candidateTotal.value = res.total
  } finally {
    candidateLoading.value = false
  }
}

function openAddMembersDialog(): void {
  candidateSearchKeyword.value = ''
  selectedCandidateIds.value = []
  addMembersDialogVisible.value = true
  void loadCandidateUsers(1)
}

function handleCandidateSelectionChange(rows: UserWithPostsItem[]): void {
  selectedCandidateIds.value = rows.map((r) => r.id)
}

async function submitAddMembers(): Promise<void> {
  if (selectedCandidateIds.value.length === 0) {
    feedback.message.warning(t('views.roleAuthorize.selectMembersRequired'))
    return
  }

  addingMembers.value = true
  try {
    const res = await roleApi.addMembers({
      role_id: roleInfo.value.id,
      user_ids: selectedCandidateIds.value,
    })
    feedback.message.success(
      res.msg || t('views.roleAuthorize.addMembersSuccess', { count: res.data.added_count }),
    )
    addMembersDialogVisible.value = false
    await membersTableRef.value?.handleSearch()
  } finally {
    addingMembers.value = false
  }
}

async function loadData(): Promise<void> {
  const roleId = Number(route.params.id)
  if (!roleId) return
  loading.value = true
  try {
    const [menusRes, apisRes, authorizedRes, deptsRes] = await Promise.all([
      menuApi.getList({ page: 1, page_size: 9999, include_controls: true }),
      apiManageApi.getList({ page: 1, page_size: 9999 }),
      roleApi.getAuthorized({ id: roleId }),
      deptApi.getList(),
    ])

    rawMenuTree.value = menusRes.data
    buildMenuIndexes(rawMenuTree.value)

    allApis.value = apisRes.data
    apiTreeOptions.value = buildApiTree(allApis.value)

    deptTreeOptions.value = deptsRes.data

    const roleData = authorizedRes.data
    roleInfo.value = {
      id: roleData.id,
      name: roleData.name,
      desc: roleData.desc || '',
    }
    dataScopeForm.data_scope = roleData.data_scope ?? 1
    dataScopeForm.data_scope_dept_ids = Array.isArray(roleData.data_scope_dept_ids)
      ? [...roleData.data_scope_dept_ids]
      : []

    checkedMenuIds.value = new Set(roleData.menus.map((item) => item.id))
    checkedApiKeys.value = roleData.apis.map((item) => item.method.toLowerCase() + item.path)
    await nextTick()
    apiTreeRef.value?.setCheckedKeys(checkedApiKeys.value, false)
    if (dataScopeForm.data_scope === 2) {
      deptTreeRef.value?.setCheckedKeys(dataScopeForm.data_scope_dept_ids, false)
    }
    if (activeTab.value === 'members') {
      void membersTableRef.value?.handleSearch()
    }
  } finally {
    loading.value = false
  }
}

watch(
  () => route.params.id,
  () => {
    void loadData()
  },
  { immediate: true },
)

async function handleSave(): Promise<void> {
  saving.value = true
  try {
    const selectedApiSet = new Set(checkedApiKeys.value)
    const apiInfos = allApis.value
      .filter((item) => selectedApiSet.has(item.method.toLowerCase() + item.path))
      .map((item) => ({ path: item.path, method: item.method }))

    const res = await roleApi.updateAuthorized({
      id: roleInfo.value.id,
      menu_ids: Array.from(checkedMenuIds.value),
      api_infos: apiInfos,
    })
    feedback.message.success(res.msg || t('views.roleAuthorize.saveSuccess'))
    await loadData()
  } finally {
    saving.value = false
  }
}
</script>
