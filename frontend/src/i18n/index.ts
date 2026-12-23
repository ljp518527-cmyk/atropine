import { computed } from 'vue'
import { useSystemStore } from '@/stores/systemStore'
import { zh } from './zh'
import { en } from './en'

export type Locale = 'zh' | 'en'

const dictionaries = { zh, en } as const

function lookup(obj: Record<string, any>, path: string): string {
  const parts = path.split('.')
  let cur: any = obj
  for (const p of parts) {
    if (cur && typeof cur === 'object' && p in cur) {
      cur = cur[p]
    } else {
      return path
    }
  }
  return typeof cur === 'string' ? cur : path
}

export function useI18n() {
  const sys = useSystemStore()
  const locale = computed(() => sys.locale)

  function t(key: string, params?: Record<string, string | number | null | undefined>): string {
    const dict = dictionaries[sys.locale] || dictionaries.zh
    let text = lookup(dict as unknown as Record<string, any>, key)
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        text = text.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v ?? ''))
      }
    }
    return text
  }

  return { t, locale, setLocale: sys.setLocale, toggleLocale: sys.toggleLocale }
}
