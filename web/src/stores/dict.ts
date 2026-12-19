import { ref } from 'vue'
import { defineStore } from 'pinia'
import { http } from '@/api/request'
import type { ApiResponse } from '@/types/api'
import type { DictItem, DictMap } from '@/types/common'

export const useDictStore = defineStore('dict', () => {
  const dictMap = ref<DictMap>({})
  const loaded = ref(false)
  let pendingRequest: Promise<DictMap> | null = null

  async function loadAllDicts(force = false): Promise<DictMap> {
    if (loaded.value && !force) {
      return dictMap.value
    }
    if (pendingRequest) {
      return pendingRequest
    }
    pendingRequest = http
      .get<ApiResponse<DictMap>>('/dict/data/all')
      .then((res) => {
        dictMap.value = res.data
        loaded.value = true
        return dictMap.value
      })
      .finally(() => {
        pendingRequest = null
      })
    return pendingRequest
  }

  function getDictOptions(dictType: string): DictItem[] {
    return dictMap.value[dictType] ?? []
  }

  function getDictItem(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): DictItem | undefined {
    if (value === null || value === undefined || value === '') {
      return undefined
    }
    const target = String(value)
    return getDictOptions(dictType).find((item) => String(item.value) === target)
  }

  function resolveDictLabel(item: DictItem): string {
    return item.label
  }

  function getDictLabel(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): string {
    const item = getDictItem(dictType, value)
    if (item) {
      return item.label
    }
    return value === null || value === undefined ? '' : String(value)
  }

  function resetDicts(): void {
    dictMap.value = {}
    loaded.value = false
  }

  return {
    dictMap,
    loaded,
    loadAllDicts,
    getDictOptions,
    getDictItem,
    resolveDictLabel,
    getDictLabel,
    resetDicts,
  }
})
