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

        <div class="flex items-center gap-2">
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
                    <el-tag v-if="!group.catalog.is_active" type="danger" size="small">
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
                        <el-tag v-if="!page.is_active" type="danger" size="small">
                          {{ t('views.roleAuthorize.disabledTag') }}
                        </el-tag>
                      </div>
                      <p v-if="page.breadcrumb" class="pl-6 text-caption text-fg-muted">
                        {{ page.breadcrumb }}
                      </p>
                      <div
                        v-if="page.buttons.some((b) => b.is_active) || page.tabs.some((tabItem) => tabItem.is_active)"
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
                            :disabled="!btn.is_active"
                            @change="(val) => toggleControl(btn, Boolean(val))"
                          >
                            <span :class="!btn.is_active ? 'text-fg-muted line-through' : 'text-fg'">
                              {{ btn.name }}
                            </span>
                          </el-checkbox>
                          <el-tag v-if="!btn.is_active" type="danger" size="small">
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
                            :disabled="!tabItem.is_active"
                            @change="(val) => toggleControl(tabItem, Boolean(val))"
                          >
                            <span :class="!tabItem.is_active ? 'text-fg-muted line-through' : 'text-fg'">
                              {{ tabItem.name }}
                            </span>
                          </el-checkbox>
                          <el-tag v-if="!tabItem.is_active" type="danger" size="small">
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
        </el-tab-pane>
      </el-tabs>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElLoading, type ElTree } from 'element-plus'
import type { TreeNodeData } from 'element-plus/es/components/tree/src/tree.type'
import { useI18n } from 'vue-i18n'
import { apiManageApi, menuApi, roleApi } from '@/api'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { usePermission } from '@/composables/usePermission'
import type { ApiItem, MenuItem } from '@/types/system'
import { feedback } from '@/utils/feedback'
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
const { filterPermTabs } = usePermission()

const loading = ref(false)
const saving = ref(false)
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

const checkedMenuIds = ref<Set<number>>(new Set())
const checkedApiKeys = ref<string[]>([])

const ancestorMap = ref<Map<number, number[]>>(new Map())
const descendantMap = ref<Map<number, number[]>>(new Map())

const visibleTabs = computed(() => filterPermTabs(AUTHORIZE_TABS))
const activeTab = ref<string | number>(visibleTabs.value[0]?.name ?? '')

function bindApiTreeRef(el: unknown): void {
  apiTreeRef.value = (el as InstanceType<typeof ElTree> | null) ?? null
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
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => ctrl.is_active)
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
      if (child.is_active) {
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
  if (!control.is_active && checked) return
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
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => ctrl.is_active)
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

async function loadData(): Promise<void> {
  const roleId = Number(route.params.id)
  if (!roleId) return
  loading.value = true
  try {
    const [menusRes, apisRes, authorizedRes] = await Promise.all([
      menuApi.getList({ page: 1, page_size: 9999, include_controls: true }),
      apiManageApi.getList({ page: 1, page_size: 9999 }),
      roleApi.getAuthorized({ id: roleId }),
    ])

    rawMenuTree.value = menusRes.data
    buildMenuIndexes(rawMenuTree.value)

    allApis.value = apisRes.data
    apiTreeOptions.value = buildApiTree(allApis.value)

    const roleData = authorizedRes.data
    roleInfo.value = {
      id: roleData.id,
      name: roleData.name,
      desc: roleData.desc || '',
    }
    checkedMenuIds.value = new Set(roleData.menus.map((item) => item.id))
    checkedApiKeys.value = roleData.apis.map((item) => item.method.toLowerCase() + item.path)
    await nextTick()
    apiTreeRef.value?.setCheckedKeys(checkedApiKeys.value, false)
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
