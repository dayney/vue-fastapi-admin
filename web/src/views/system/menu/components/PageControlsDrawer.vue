<script setup>
import { computed, reactive, ref, watch } from 'vue'
import {
  NButton,
  NCard,
  NDrawer,
  NDrawerContent,
  NEmpty,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NModal,
  NPopconfirm,
  NSpace,
  NSpin,
  NSwitch,
  NTag,
} from 'naive-ui'
import TheIcon from '@/components/icon/TheIcon.vue'
import { usePermission } from '@/composables'
import api from '@/api'

const CONTROL_SECTIONS = [
  {
    type: 'button',
    title: '受控按钮',
    typeLabel: '按钮',
    addLabel: '新增按钮',
    emptyText: '暂未注册受控按钮',
    tagType: 'info',
    permPlaceholder: '例如：system:user:create',
    namePlaceholder: '例如：新增用户',
  },
  {
    type: 'tab',
    title: '受控 Tab 页签',
    typeLabel: 'Tab 页签',
    addLabel: '新增 Tab 页签',
    emptyText: '暂未注册受控 Tab 页签',
    tagType: 'warning',
    permPlaceholder: '例如：system:role:tab:menu',
    namePlaceholder: '例如：菜单权限页签',
  },
]

const PERMS_REGEX = /^[a-z][a-z0-9_]*(:[a-z0-9_-]+)+$/

const props = defineProps({
  show: {
    type: Boolean,
    default: false,
  },
  pageMenu: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['update:show', 'updated'])
const { hasPerm } = usePermission()

const drawerShow = computed({
  get: () => props.show,
  set: (val) => emit('update:show', val),
})

const loading = ref(false)
const togglingId = ref(0)
const controlsByType = reactive({
  button: [],
  tab: [],
})

const modalVisible = ref(false)
const modalMode = ref('add')
const modalSaving = ref(false)
const formRef = ref(null)
const controlForm = ref({
  id: undefined,
  menu_type: 'button',
  parent_id: 0,
  name: '',
  perms: '',
  order: 1,
  is_active: true,
})

const activeSectionMeta = computed(
  () => CONTROL_SECTIONS.find((s) => s.type === controlForm.value.menu_type) || CONTROL_SECTIONS[0]
)

const modalTitle = computed(
  () => `${modalMode.value === 'edit' ? '编辑' : '新增'}${activeSectionMeta.value.typeLabel}`
)

const formRules = {
  name: [
    {
      required: true,
      message: '请输入控件名称',
      trigger: ['input', 'blur'],
    },
  ],
  perms: [
    {
      required: true,
      message: '请输入权限标识',
      trigger: ['input', 'blur'],
    },
    {
      validator: (_, value) => {
        if (!value || !PERMS_REGEX.test(value.trim())) {
          return new Error('格式需为 module:page:action，如 system:user:create')
        }
        return true
      },
      trigger: ['input', 'blur'],
    },
  ],
}

async function fetchControls() {
  if (!props.pageMenu?.id) return
  loading.value = true
  try {
    const res = await api.getMenuControls({ menu_id: props.pageMenu.id })
    controlsByType.button = res.data.buttons || []
    controlsByType.tab = res.data.tabs || []
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.show, props.pageMenu?.id],
  ([visible, menuId]) => {
    if (visible && menuId) {
      fetchControls()
    }
  }
)

function openAddModal(sectionType) {
  modalMode.value = 'add'
  const currentList = controlsByType[sectionType]
  controlForm.value = {
    id: undefined,
    menu_type: sectionType,
    parent_id: props.pageMenu.id,
    name: '',
    perms: '',
    order: currentList.length + 1,
    is_active: true,
  }
  modalVisible.value = true
}

function openEditModal(item) {
  modalMode.value = 'edit'
  controlForm.value = {
    id: item.id,
    menu_type: item.menu_type,
    parent_id: item.parent_id,
    name: item.name,
    perms: item.perms,
    order: item.order ?? 1,
    is_active: item.is_active ?? true,
  }
  modalVisible.value = true
}

async function handleSaveControl() {
  await formRef.value?.validate()
  modalSaving.value = true
  try {
    const payload = {
      ...controlForm.value,
      name: controlForm.value.name.trim(),
      perms: controlForm.value.perms.trim(),
    }
    const isEdit = modalMode.value === 'edit'
    const res = isEdit ? await api.updateMenu(payload) : await api.createMenu(payload)
    $message?.success(res.msg || (isEdit ? '更新成功' : '新建成功'))
    modalVisible.value = false
    await fetchControls()
    emit('updated')
  } finally {
    modalSaving.value = false
  }
}

async function handleToggleActive(item, nextValue) {
  togglingId.value = item.id
  try {
    const res = await api.updateMenu({ id: item.id, is_active: nextValue })
    item.is_active = nextValue
    $message?.success(res.msg || (nextValue ? '已激活' : '已停用'))
    emit('updated')
  } finally {
    togglingId.value = 0
  }
}

async function handleDeleteControl(item) {
  const res = await api.deleteMenu({ id: item.id })
  $message?.success(res.msg || '删除成功')
  await fetchControls()
  emit('updated')
}
</script>

<template>
  <NDrawer v-model:show="drawerShow" placement="right" :width="760">
    <NDrawerContent closable>
      <template #header>
        <div class="flex items-center gap-10">
          <span>页面控件管理</span>
          <NTag v-if="pageMenu" type="primary" size="small">
            {{ pageMenu.name }}
          </NTag>
          <span v-if="pageMenu?.path" class="text-12 font-normal text-gray-400">
            {{ pageMenu.path }}
          </span>
        </div>
      </template>

      <NSpin :show="loading">
        <div class="flex flex-col gap-16">
          <NCard
            v-for="section in CONTROL_SECTIONS"
            :key="section.type"
            size="small"
            :title="`${section.title}（${controlsByType[section.type].length}）`"
          >
            <template #header-extra>
              <NButton
                v-permission="'system:menu:create'"
                size="small"
                type="primary"
                @click="openAddModal(section.type)"
              >
                <TheIcon icon="material-symbols:add" :size="16" class="mr-4" />
                {{ section.addLabel }}
              </NButton>
            </template>

            <NEmpty
              v-if="controlsByType[section.type].length === 0"
              :description="section.emptyText"
              size="small"
            />

            <div v-else class="flex flex-col gap-8">
              <div
                v-for="item in controlsByType[section.type]"
                :key="item.id"
                class="flex items-center justify-between gap-12 border border-gray-200 rounded-6 px-12 py-8 dark:border-gray-700"
              >
                <div class="min-w-0 flex flex-1 items-center gap-10">
                  <NTag :type="section.tagType" size="small" :bordered="false">
                    #{{ item.order }}
                  </NTag>
                  <span class="font-500">{{ item.name }}</span>
                  <NTag size="small" :bordered="true" class="font-mono">
                    {{ item.perms }}
                  </NTag>
                  <NTag v-if="!item.is_active" type="error" size="small">已停用</NTag>
                </div>

                <NSpace align="center" :size="10">
                  <NSwitch
                    :value="item.is_active"
                    size="small"
                    :loading="togglingId === item.id"
                    :disabled="!hasPerm('system:menu:update')"
                    @update:value="(val) => handleToggleActive(item, val)"
                  >
                    <template #checked>激活</template>
                    <template #unchecked>停用</template>
                  </NSwitch>
                  <NButton
                    v-if="hasPerm('system:menu:update')"
                    size="tiny"
                    quaternary
                    type="info"
                    @click="openEditModal(item)"
                  >
                    编辑
                  </NButton>
                  <NPopconfirm
                    v-if="hasPerm('system:menu:delete')"
                    @positive-click="handleDeleteControl(item)"
                  >
                    <template #trigger>
                      <NButton size="tiny" quaternary type="error">删除</NButton>
                    </template>
                    确定删除「{{ item.name }}」吗？
                  </NPopconfirm>
                </NSpace>
              </div>
            </div>
          </NCard>
        </div>
      </NSpin>

      <NModal
        v-model:show="modalVisible"
        preset="card"
        style="width: 480px"
        :title="modalTitle"
        :mask-closable="false"
      >
        <NForm
          ref="formRef"
          :model="controlForm"
          :rules="formRules"
          label-placement="left"
          label-align="left"
          :label-width="90"
        >
          <NFormItem label="所属页面">
            <NInput :value="pageMenu?.name || ''" disabled />
          </NFormItem>
          <NFormItem label="控件类型">
            <NTag :type="activeSectionMeta.tagType" size="small">
              {{ activeSectionMeta.typeLabel }}
            </NTag>
          </NFormItem>
          <NFormItem label="控件名称" path="name">
            <NInput
              v-model:value="controlForm.name"
              :placeholder="activeSectionMeta.namePlaceholder"
              clearable
            />
          </NFormItem>
          <NFormItem label="权限标识" path="perms">
            <NInput
              v-model:value="controlForm.perms"
              :placeholder="activeSectionMeta.permPlaceholder"
              clearable
            />
          </NFormItem>
          <NFormItem label="显示排序" path="order">
            <NInputNumber v-model:value="controlForm.order" :min="0" />
          </NFormItem>
          <NFormItem label="是否激活" path="is_active">
            <NSwitch v-model:value="controlForm.is_active" />
          </NFormItem>
        </NForm>
        <template #footer>
          <div class="flex justify-end gap-10">
            <NButton @click="modalVisible = false">取消</NButton>
            <NButton type="primary" :loading="modalSaving" @click="handleSaveControl">
              保存
            </NButton>
          </div>
        </template>
      </NModal>
    </NDrawerContent>
  </NDrawer>
</template>
