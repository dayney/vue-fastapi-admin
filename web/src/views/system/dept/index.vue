<script setup>
import { computed, h, onMounted, ref } from 'vue'
import { NButton, NForm, NFormItem, NInput, NInputNumber, NPopconfirm, NTreeSelect } from 'naive-ui'

import CommonPage from '@/components/page/CommonPage.vue'
import QueryBarItem from '@/components/query-bar/QueryBarItem.vue'
import CrudModal from '@/components/table/CrudModal.vue'
import CrudTable from '@/components/table/CrudTable.vue'
import TheIcon from '@/components/icon/TheIcon.vue'

import { renderIcon } from '@/utils'
import { useCRUD, usePermission } from '@/composables'
import { useUserStore } from '@/store'
import api from '@/api'

defineOptions({ name: '部门管理' })

const $table = ref(null)
const queryItems = ref({})
const { hasPerm } = usePermission()
const userStore = useUserStore()

const {
  modalVisible,
  modalAction,
  modalTitle,
  modalLoading,
  handleSave,
  modalForm,
  modalFormRef,
  handleEdit,
  handleDelete,
  handleAdd,
} = useCRUD({
  // ⚠️ [Bug Fix] 原弹窗标题名称硬编码为 'API'，导致新增/编辑部门时错误显示「新增API / 编辑API」
  // 原因：从 API 管理页面复制 useCRUD 配置时未修改 name 字段
  // 修复：将 name 修正为 '部门'
  name: '部门',
  initForm: { order: 0, parent_id: 0 },
  doCreate: api.createDept,
  doUpdate: api.updateDept,
  doDelete: api.deleteDept,
  refresh: () => {
    $table.value?.handleSearch()
    loadDeptTree()
  },
})

const deptTree = ref([])

async function loadDeptTree() {
  const res = await api.getDepts()
  deptTree.value = res.data
}

function markSubtreeDisabled(nodes, targetId, parentDisabled = false) {
  return nodes.map((node) => {
    const disabled = parentDisabled || node.id === targetId
    return {
      ...node,
      disabled,
      children: node.children ? markSubtreeDisabled(node.children, targetId, disabled) : [],
    }
  })
}

const selectableDeptOptions = computed(() => {
  const children =
    modalAction.value === 'edit' && modalForm.value.id
      ? markSubtreeDisabled(deptTree.value, modalForm.value.id)
      : deptTree.value
  return [{ id: 0, name: '顶级部门', children }]
})

// ⚠️ [Bug Fix] 原逻辑在编辑顶级部门（parent_id === 0）时无条件禁用父级部门，且未校验超级管理员身份
// 原因：硬编码根据 row.parent_id === 0 控制 isDisabled，导致超级管理员无法调整顶级部门归属，而非超级管理员却可修改子部门父级
// 修复：编辑部门时仅依据当前用户是否为超级管理员控制禁用状态（超级管理员可修改，非超级管理员不可修改），新增部门保持可选
const isParentDeptDisabled = computed(() => modalAction.value === 'edit' && !userStore.isSuperUser)

onMounted(() => {
  $table.value?.handleSearch()
  loadDeptTree()
})

const deptRules = {
  name: [
    {
      required: true,
      message: '请输入部门名称',
      trigger: ['input', 'blur', 'change'],
    },
  ],
}

const columns = [
  {
    title: '部门名称',
    key: 'name',
    width: 'auto',
    align: 'center',
    ellipsis: { tooltip: true },
  },
  {
    title: '备注',
    key: 'desc',
    align: 'center',
    width: 'auto',
    ellipsis: { tooltip: true },
  },
  {
    title: '操作',
    key: 'actions',
    width: 'auto',
    align: 'center',
    fixed: 'right',
    render(row) {
      return [
        hasPerm('system:dept:update') &&
          h(
            NButton,
            {
              size: 'small',
              type: 'primary',
              style: 'margin-left: 8px;',
              onClick: () => handleEdit(row),
            },
            {
              default: () => '编辑',
              icon: renderIcon('material-symbols:edit', { size: 16 }),
            }
          ),
        hasPerm('system:dept:delete') &&
          h(
            NPopconfirm,
            {
              onPositiveClick: () => handleDelete({ dept_id: row.id }, false),
              onNegativeClick: () => {},
            },
            {
              trigger: () =>
                h(
                  NButton,
                  {
                    size: 'small',
                    type: 'error',
                    style: 'margin-left: 8px;',
                  },
                  {
                    default: () => '删除',
                    icon: renderIcon('material-symbols:delete-outline', { size: 16 }),
                  }
                ),
              default: () => h('div', {}, '确定删除该部门吗?'),
            }
          ),
      ].filter(Boolean)
    },
  },
]
</script>

<template>
  <!-- 业务页面 -->
  <CommonPage show-footer title="部门列表">
    <template #action>
      <div>
        <NButton
          v-permission="'system:dept:create'"
          class="float-right mr-15"
          type="primary"
          @click="handleAdd"
        >
          <TheIcon icon="material-symbols:add" :size="18" class="mr-5" />新建部门
        </NButton>
      </div>
    </template>
    <!-- 表格 -->
    <CrudTable
      ref="$table"
      v-model:query-items="queryItems"
      :columns="columns"
      :get-data="api.getDepts"
    >
      <template #queryBar>
        <QueryBarItem label="部门名称" :label-width="80">
          <NInput
            v-model:value="queryItems.name"
            clearable
            type="text"
            placeholder="请输入部门名称"
            @keypress.enter="$table?.handleSearch()"
          />
        </QueryBarItem>
      </template>
    </CrudTable>

    <!-- 新增/编辑 弹窗 -->
    <CrudModal
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      @save="handleSave"
    >
      <NForm
        ref="modalFormRef"
        label-placement="left"
        label-align="left"
        :label-width="80"
        :model="modalForm"
        :rules="deptRules"
      >
        <NFormItem label="父级部门" path="parent_id">
          <NTreeSelect
            v-model:value="modalForm.parent_id"
            :options="selectableDeptOptions"
            key-field="id"
            label-field="name"
            placeholder="请选择父级部门"
            default-expand-all
            :disabled="isParentDeptDisabled"
          ></NTreeSelect>
        </NFormItem>
        <NFormItem label="部门名称" path="name">
          <NInput v-model:value="modalForm.name" clearable placeholder="请输入部门名称" />
        </NFormItem>
        <NFormItem label="备注" path="desc">
          <NInput v-model:value="modalForm.desc" type="textarea" clearable />
        </NFormItem>
        <NFormItem label="排序" path="order">
          <NInputNumber v-model:value="modalForm.order" :min="0"></NInputNumber>
        </NFormItem>
      </NForm>
    </CrudModal>
  </CommonPage>
</template>
