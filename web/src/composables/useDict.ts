import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useDictStore } from '@/stores/dict'
import type { DictItem } from '@/types/common'

export interface LocalizedDictOption extends DictItem {
  displayLabel: string
}

export function useDict(...dictTypes: string[]) {
  const dictStore = useDictStore()
  const { locale } = useI18n()

  onMounted(() => {
    if (!dictStore.loaded) {
      void dictStore.loadAllDicts().catch(() => undefined)
    }
  })

  function localizeItem(item: DictItem): LocalizedDictOption {
    return {
      ...item,
      displayLabel: item.label_i18n?.[locale.value] || item.label,
    }
  }

  function getOptions(dictType: string): LocalizedDictOption[] {
    return dictStore.getDictOptions(dictType).map(localizeItem)
  }

  function getItem(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): LocalizedDictOption | undefined {
    const found = dictStore.getDictItem(dictType, value)
    return found ? localizeItem(found) : undefined
  }

  function getLabel(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): string {
    return dictStore.getDictLabel(dictType, value, locale.value)
  }

  const dicts = computed<Record<string, LocalizedDictOption[]>>(() => {
    const res: Record<string, LocalizedDictOption[]> = {}
    for (const type of dictTypes) {
      res[type] = getOptions(type)
    }
    return res
  })

  return {
    dicts,
    getOptions,
    getItem,
    getLabel,
    refreshDicts: () => dictStore.loadAllDicts(true),
  }
}
