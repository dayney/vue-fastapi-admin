import { ref } from 'vue'
import { defineStore } from 'pinia'
import { http } from '@/api/request'
import { i18n } from '@/i18n'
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

  function resolveDictLabel(item: DictItem, locale?: string): string {
    const activeLocale = locale ?? i18n.global.locale.value
    return item.label_i18n?.[activeLocale] || item.label
  }

  function getDictLabel(
    dictType: string,
    value: string | number | boolean | null | undefined,
    locale?: string,
  ): string {
    const item = getDictItem(dictType, value)
    if (item) {
      return resolveDictLabel(item, locale)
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
