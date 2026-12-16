<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NCard,
  NCheckbox,
  NEmpty,
  NInput,
  NSpace,
  NSpin,
  NTabPane,
  NTabs,
  NTag,
  NTree,
} from 'naive-ui'

import CommonPage from '@/components/page/CommonPage.vue'
import TheIcon from '@/components/icon/TheIcon.vue'
import { usePermission } from '@/composables'
import api from '@/api'
import { AUTHORIZE_TABS } from './constants'

defineOptions({ name: 'RoleAuthorize' })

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

const rawMenuTree = ref([])
const allApis = ref([])
const apiTreeOptions = ref([])

// 已勾选集合（使用新 Set 赋值以保证 Vue 响应式触发）
const checkedMenuIds = ref(new Set())
const checkedApiKeys = ref([])

// 节点索引：祖先链、后代链与节点映射，确保提交满足后端 Fail-Fast 父子完整性校验
const ancestorMap = ref(new Map())
const descendantMap = ref(new Map())

const visibleTabs = computed(() => filterPermTabs(AUTHORIZE_TABS))
const activeTab = ref(visibleTabs.value[0]?.name || '')

watch(
  visibleTabs,
  (tabs) => {
    if (!tabs.some((tab) => tab.name === activeTab.value)) {
      activeTab.value = tabs[0]?.name || ''
    }
  },
  { immediate: true }
)

function buildMenuIndexes(tree) {
  const nextAncestors = new Map()
  const nextDescendants = new Map()

  function walk(node, ancestors) {
    nextAncestors.set(node.id, ancestors)
    const descendants = []
    for (const child of node.children || []) {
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

function buildApiTree(data) {
  const groupedData = {}
  data.forEach((item) => {
    const tags = item.tags || '未分组'
    const pathParts = item.path.split('/')
    const groupPath = pathParts.slice(0, -1).join('/') || item.path
    const summary = tags.charAt(0).toUpperCase() + tags.slice(1)
    const uniqueId = item.method.toLowerCase() + item.path
    if (!(groupPath in groupedData)) {
      groupedData[groupPath] = { unique_id: groupPath, path: groupPath, summary, children: [] }
    }
    groupedData[groupPath].children.push({
      id: item.id,
      path: item.path,
      method: item.method,
      summary: item.summary,
      unique_id: uniqueId,
    })
  })
  return Object.values(groupedData)
}

function collectPagesInCatalog(catalogNode, breadcrumb = []) {
  const pages = []
  for (const child of catalogNode.children || []) {
    if (child.menu_type === 'menu') {
      const controls = child.children || []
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

const matrixGroups = computed(() => {
  const groups = []
  const standalonePages = []

  for (const root of rawMenuTree.value) {
    if (root.menu_type === 'catalog') {
      groups.push({
        key: `catalog-${root.id}`,
        catalog: root,
        pages: collectPagesInCatalog(root),
      })
    } else if (root.menu_type === 'menu') {
      const controls = root.children || []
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

const filteredMatrixGroups = computed(() => {
  const kw = searchKeyword.value.trim().toLowerCase()
  if (!kw) return matrixGroups.value

  return matrixGroups.value
    .map((group) => {
      const catalogMatched = group.catalog?.name?.toLowerCase().includes(kw)
      if (catalogMatched) return group

      const matchedPages = group.pages
        .map((page) => {
          const pageMatched =
            page.name.toLowerCase().includes(kw) || page.path.toLowerCase().includes(kw)
          if (pageMatched) return page

          const matchedButtons = page.buttons.filter(
            (btn) => btn.name.toLowerCase().includes(kw) || btn.perms?.toLowerCase().includes(kw)
          )
          const matchedTabs = page.tabs.filter(
            (tab) => tab.name.toLowerCase().includes(kw) || tab.perms?.toLowerCase().includes(kw)
          )
          if (matchedButtons.length > 0 || matchedTabs.length > 0) {
            return {
              ...page,
              buttons: matchedButtons,
              tabs: matchedTabs,
            }
          }
          return null
        })
        .filter(Boolean)

      if (matchedPages.length === 0) return null
      return { ...group, pages: matchedPages }
    })
    .filter(Boolean)
})

function isChecked(id) {
  return checkedMenuIds.value.has(id)
}

function isCatalogIndeterminate(catalogId) {
  const descendants = descendantMap.value.get(catalogId) || []
  if (descendants.length === 0) return false
  const checkedCount = descendants.filter((id) => checkedMenuIds.value.has(id)).length
  return checkedCount > 0 && checkedCount < descendants.length
}

function isPageControlsAllChecked(page) {
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => ctrl.is_active)
  return (
    activeControls.length > 0 &&
    activeControls.every((ctrl) => checkedMenuIds.value.has(ctrl.id))
  )
}

function toggleCatalog(catalogNode, checked) {
  const next = new Set(checkedMenuIds.value)
  const descendants = descendantMap.value.get(catalogNode.id) || []
  if (checked) {
    next.add(catalogNode.id)
    for (const ancId of ancestorMap.value.get(catalogNode.id) || []) {
      next.add(ancId)
    }
    // 勾目录时保留既有逻辑或仅勾其下页面节点，不盲目开启未启用的控件，仅自动包含激活子页面
    for (const child of collectPagesInCatalog(catalogNode)) {
      if (child.is_active) {
        next.add(child.id)
        for (const ancId of ancestorMap.value.get(child.id) || []) {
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

function togglePage(page, checked) {
  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(page.id)
    for (const ancId of ancestorMap.value.get(page.id) || []) {
      next.add(ancId)
    }
  } else {
    next.delete(page.id)
    for (const descId of descendantMap.value.get(page.id) || []) {
      next.delete(descId)
    }
  }
  checkedMenuIds.value = next
}

function toggleControl(control, checked) {
  if (!control.is_active && checked) return
  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(control.id)
    for (const ancId of ancestorMap.value.get(control.id) || []) {
      next.add(ancId)
    }
  } else {
    next.delete(control.id)
  }
  checkedMenuIds.value = next
}

function toggleAllActiveControls(page, checked) {
  const activeControls = [...page.buttons, ...page.tabs].filter((ctrl) => ctrl.is_active)
  if (activeControls.length === 0) return

  const next = new Set(checkedMenuIds.value)
  if (checked) {
    next.add(page.id)
    for (const ancId of ancestorMap.value.get(page.id) || []) {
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

async function loadData() {
  const roleId = Number(route.params.id)
  if (!roleId) return
  loading.value = true
  try {
    const [menusRes, apisRes, authorizedRes] = await Promise.all([
      api.getMenus({ page: 1, page_size: 9999, include_controls: true }),
      api.getApis({ page: 1, page_size: 9999 }),
      api.getRoleAuthorized({ id: roleId }),
    ])

    rawMenuTree.value = menusRes.data || []
    buildMenuIndexes(rawMenuTree.value)

    allApis.value = apisRes.data || []
    apiTreeOptions.value = buildApiTree(allApis.value)

    const roleData = authorizedRes.data
    roleInfo.value = {
      id: roleData.id,
      name: roleData.name,
      desc: roleData.desc || '',
    }
    checkedMenuIds.value = new Set((roleData.menus || []).map((item) => item.id))
    checkedApiKeys.value = (roleData.apis || []).map((item) => item.method.toLowerCase() + item.path)
  } finally {
    loading.value = false
  }
}

watch(
  () => route.params.id,
  () => {
    loadData()
  },
  { immediate: true }
)

async function handleSave() {
  saving.value = true
  try {
    const selectedApiSet = new Set(checkedApiKeys.value)
    const apiInfos = allApis.value
      .filter((item) => selectedApiSet.has(item.method.toLowerCase() + item.path))
      .map((item) => ({ path: item.path, method: item.method }))

    const res = await api.updateRoleAuthorized({
      id: roleInfo.value.id,
      menu_ids: Array.from(checkedMenuIds.value),
      api_infos: apiInfos,
    })
    $message?.success(res.msg || '权限保存成功')
    await loadData()
  } finally {
    saving.value = false
  }
}

function goBack() {
  router.push('/system/role')
}
</script>

<template>
  <CommonPage show-footer>
    <template #header>
      <div class="w-full flex flex-wrap items-center justify-between gap-12">
        <div class="flex flex-wrap items-center gap-12">
          <NButton quaternary @click="goBack">
            <TheIcon icon="material-symbols:arrow-back" :size="18" class="mr-4" />返回角色列表
          </NButton>
          <h2 class="text-20 font-500 text-hex-333 dark:text-hex-ccc">设置角色权限</h2>
          <div class="flex items-center gap-8 rounded-6 bg-gray-100 px-12 py-4 dark:bg-dark">
            <span class="text-13 text-gray-500">当前角色：</span>
            <NTag type="primary" size="medium" :bordered="false">
              {{ roleInfo.name || '加载中...' }}
            </NTag>
            <span v-if="roleInfo.desc" class="text-12 text-gray-400">
              （{{ roleInfo.desc }}）
            </span>
          </div>
        </div>

        <NSpace>
          <NButton :disabled="loading || saving" @click="loadData">重置</NButton>
          <NButton
            v-permission="'system:role:authorize'"
            type="primary"
            :loading="saving"
            @click="handleSave"
          >
            保存权限
          </NButton>
        </NSpace>
      </div>
    </template>

    <NSpin :show="loading">
      <NEmpty v-if="!loading && visibleTabs.length === 0" description="暂无可配置的权限页签" />

      <NTabs v-else v-model:value="activeTab" type="line" animated>
        <NTabPane
          v-for="tab in visibleTabs"
          :key="tab.name"
          :name="tab.name"
          :tab="tab.label"
          display-directive="show"
        >
          <template v-if="tab.name === 'menu'">
            <div class="mb-16 flex items-center justify-between gap-12">
              <NInput
                v-model:value="searchKeyword"
                clearable
                placeholder="筛选菜单名称、按钮、Tab 或权限标识"
                style="max-width: 360px"
              />
              <span class="text-12 text-gray-400">
                提示：勾选按钮或 Tab 会自动关联选中所属页面与目录；已停用控件不可勾选。
              </span>
            </div>

            <NEmpty v-if="filteredMatrixGroups.length === 0" description="暂无匹配的菜单或控件" />

            <div v-else class="flex flex-col gap-16">
              <NCard v-for="group in filteredMatrixGroups" :key="group.key" size="small">
                <template #header>
                  <div v-if="group.catalog" class="flex items-center gap-8">
                    <NCheckbox
                      :checked="isChecked(group.catalog.id)"
                      :indeterminate="!isChecked(group.catalog.id) && isCatalogIndeterminate(group.catalog.id)"
                      @update:checked="(val) => toggleCatalog(group.catalog, val)"
                    >
                      <span class="font-600">{{ group.catalog.name }}</span>
                    </NCheckbox>
                    <NTag size="small" :bordered="false">目录</NTag>
                    <NTag v-if="!group.catalog.is_active" type="error" size="small">已停用</NTag>
                  </div>
                  <span v-else class="font-600">独立页面</span>
                </template>

                <div class="overflow-x-auto">
                  <div
                    class="grid grid-cols-12 border-b border-gray-200 bg-gray-50 px-12 py-8 text-13 font-600 text-gray-600 dark:border-gray-700 dark:bg-dark"
                  >
                    <div class="col-span-3">菜单页面</div>
                    <div class="col-span-5">操作按钮</div>
                    <div class="col-span-4">Tab 页签</div>
                  </div>

                  <div
                    v-for="page in group.pages"
                    :key="page.id"
                    class="grid grid-cols-12 items-start gap-12 border-b border-gray-100 px-12 py-12 last:border-b-0 dark:border-gray-800"
                  >
                    <!-- 第 1 列：菜单页面 -->
                    <div class="col-span-3 flex flex-col gap-4">
                      <div class="flex flex-wrap items-center gap-6">
                        <NCheckbox
                          :checked="isChecked(page.id)"
                          @update:checked="(val) => togglePage(page, val)"
                        >
                          <span class="font-500">{{ page.name }}</span>
                        </NCheckbox>
                        <NTag v-if="!page.is_active" type="error" size="small">已停用</NTag>
                      </div>
                      <div v-if="page.breadcrumb" class="pl-22 text-12 text-gray-400">
                        {{ page.breadcrumb }}
                      </div>
                      <div
                        v-if="page.buttons.some((b) => b.is_active) || page.tabs.some((t) => t.is_active)"
                        class="pl-22"
                      >
                        <NButton
                          text
                          size="tiny"
                          type="primary"
                          @click="toggleAllActiveControls(page, !isPageControlsAllChecked(page))"
                        >
                          {{ isPageControlsAllChecked(page) ? '取消本页控件' : '全选本页控件' }}
                        </NButton>
                      </div>
                    </div>

                    <!-- 第 2 列：操作按钮 -->
                    <div class="col-span-5">
                      <span v-if="page.buttons.length === 0" class="text-12 text-gray-400">—</span>
                      <div v-else class="flex flex-wrap gap-x-16 gap-y-8">
                        <div
                          v-for="btn in page.buttons"
                          :key="btn.id"
                          class="flex items-center gap-6"
                        >
                          <NCheckbox
                            :checked="isChecked(btn.id)"
                            :disabled="!btn.is_active"
                            @update:checked="(val) => toggleControl(btn, val)"
                          >
                            <span :class="!btn.is_active ? 'text-gray-400 line-through' : ''">
                              {{ btn.name }}
                            </span>
                          </NCheckbox>
                          <NTag v-if="!btn.is_active" type="error" size="small">已停用</NTag>
                        </div>
                      </div>
                    </div>

                    <!-- 第 3 列：Tab 页签 -->
                    <div class="col-span-4">
                      <span v-if="page.tabs.length === 0" class="text-12 text-gray-400">—</span>
                      <div v-else class="flex flex-wrap gap-x-16 gap-y-8">
                        <div
                          v-for="tabItem in page.tabs"
                          :key="tabItem.id"
                          class="flex items-center gap-6"
                        >
                          <NCheckbox
                            :checked="isChecked(tabItem.id)"
                            :disabled="!tabItem.is_active"
                            @update:checked="(val) => toggleControl(tabItem, val)"
                          >
                            <span :class="!tabItem.is_active ? 'text-gray-400 line-through' : ''">
                              {{ tabItem.name }}
                            </span>
                          </NCheckbox>
                          <NTag v-if="!tabItem.is_active" type="error" size="small">已停用</NTag>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </NCard>
            </div>
          </template>

          <template v-else-if="tab.name === 'api'">
            <div class="mb-16">
              <NInput
                v-model:value="apiPattern"
                clearable
                placeholder="筛选接口路径或描述"
                style="max-width: 360px"
              />
            </div>
            <NTree
              :data="apiTreeOptions"
              :checked-keys="checkedApiKeys"
              :pattern="apiPattern"
              :show-irrelevant-nodes="false"
              key-field="unique_id"
              label-field="summary"
              checkable
              :default-expand-all="true"
              :block-line="true"
              :selectable="false"
              cascade
              @update:checked-keys="(v) => (checkedApiKeys = v)"
            />
          </template>
        </NTabPane>
      </NTabs>
    </NSpin>
  </CommonPage>
</template>
