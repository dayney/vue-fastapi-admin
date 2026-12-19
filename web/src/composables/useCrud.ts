import { computed, ref, type Ref } from 'vue'
import type { FormInstance } from 'element-plus'
import type { ApiResponse } from '@/types/api'
import { feedback } from '@/utils/feedback'

export type CrudAction = 'add' | 'edit' | 'view'

export interface UseCrudOptions<
  TForm extends object,
  TCreatePayload = TForm,
  TUpdatePayload = TForm,
  TDeleteParams = Record<string, unknown>,
> {
  name: string | (() => string)
  initForm: () => TForm
  doCreate?: (form: TCreatePayload) => Promise<ApiResponse<unknown>>
  doUpdate?: (form: TUpdatePayload) => Promise<ApiResponse<unknown>>
  doDelete?: (params: TDeleteParams) => Promise<ApiResponse<unknown>>
  refresh: () => void | Promise<void>
}

export function useCrud<
  TForm extends object,
  TCreatePayload = TForm,
  TUpdatePayload = TForm,
  TDeleteParams = Record<string, unknown>,
>(options: UseCrudOptions<TForm, TCreatePayload, TUpdatePayload, TDeleteParams>) {
  const modalVisible = ref(false)
  const modalAction = ref<CrudAction>('add')
  const modalLoading = ref(false)
  const modalFormRef = ref<FormInstance | null>(null)
  const modalForm = ref<TForm>(options.initForm()) as Ref<TForm>

  const actionLabelMap: Record<CrudAction, () => string> = {
    add: () => '新增',
    edit: () => '编辑',
    view: () => '查看',
  }

  const modalTitle = computed(() => {
    const entity = typeof options.name === 'function' ? options.name() : options.name
    return `${actionLabelMap[modalAction.value]()} ${entity}`
  })

  function bindModalFormRef(el: unknown): void {
    modalFormRef.value = (el as FormInstance | null) ?? null
  }

  function handleAdd(preset?: Partial<TForm>): void {
    modalAction.value = 'add'
    modalForm.value = { ...options.initForm(), ...preset }
    modalVisible.value = true
  }

  function handleEdit(row: Partial<TForm>): void {
    modalAction.value = 'edit'
    modalForm.value = { ...options.initForm(), ...row }
    modalVisible.value = true
  }

  function handleView(row: Partial<TForm>): void {
    modalAction.value = 'view'
    modalForm.value = { ...options.initForm(), ...row }
    modalVisible.value = true
  }

  async function handleSave(afterSave?: () => void): Promise<void> {
    if (modalAction.value === 'view') {
      modalVisible.value = false
      return
    }

    const formEl = modalFormRef.value
    if (formEl) {
      const valid = await formEl
        .validate()
        .then(() => true)
        .catch(() => false)
      if (!valid) return
    }

    modalLoading.value = true
    try {
      if (modalAction.value === 'add') {
        if (!options.doCreate) {
          throw new Error('doCreate handler is required for add action')
        }
        const res = await options.doCreate(modalForm.value as unknown as TCreatePayload)
        feedback.message.success(res.msg || '新增成功')
      } else {
        if (!options.doUpdate) {
          throw new Error('doUpdate handler is required for edit action')
        }
        const res = await options.doUpdate(modalForm.value as unknown as TUpdatePayload)
        feedback.message.success(res.msg || '更新成功')
      }
      modalVisible.value = false
      afterSave?.()
      await options.refresh()
    } finally {
      modalLoading.value = false
    }
  }

  async function handleDelete(params: TDeleteParams): Promise<void> {
    if (!options.doDelete) {
      throw new Error('doDelete handler is required for delete action')
    }
    modalLoading.value = true
    try {
      const res = await options.doDelete(params)
      feedback.message.success(res.msg || '删除成功')
      await options.refresh()
    } finally {
      modalLoading.value = false
    }
  }

  return {
    modalVisible,
    modalAction,
    modalTitle,
    modalLoading,
    modalForm,
    modalFormRef,
    bindModalFormRef,
    handleAdd,
    handleEdit,
    handleView,
    handleSave,
    handleDelete,
  }
}
