import { computed, onMounted } from 'vue'
import { useDictStore } from '@/stores/dict'
import type { DictItem } from '@/types/common'

export interface LocalizedDictOption extends DictItem {
  displayLabel: string
}

export function useDict(...dictTypes: string[]) {
  const dictStore = useDictStore()

  onMounted(() => {
    if (!dictStore.loaded) {
      void dictStore.loadAllDicts().catch(() => undefined)
    }
  })

  function toOption(item: DictItem): LocalizedDictOption {
    return {
      ...item,
      displayLabel: item.label,
    }
  }

  function getOptions(dictType: string): LocalizedDictOption[] {
    return dictStore.getDictOptions(dictType).map(toOption)
  }

  function getItem(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): LocalizedDictOption | undefined {
    const found = dictStore.getDictItem(dictType, value)
    return found ? toOption(found) : undefined
  }

  function getLabel(
    dictType: string,
    value: string | number | boolean | null | undefined,
  ): string {
    return dictStore.getDictLabel(dictType, value)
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
