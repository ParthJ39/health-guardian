import { en, type MessageKey } from './en'

// One dictionary for now. A Hindi dictionary will use the same keys; until a key
// is translated, the English text is shown.
const dictionaries: Record<string, Partial<Record<MessageKey, string>>> = { en }

export const locale = 'en'
const dateLocale = 'en-IN'

export function t(key: MessageKey, vars?: Record<string, string | number>): string {
  const text = dictionaries[locale]?.[key] ?? en[key]
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (_, k: string) => (k in vars ? String(vars[k]) : `{${k}}`))
}

export const fmt = {
  day: (d: Date) => d.toLocaleDateString(dateLocale, { weekday: 'short', day: 'numeric', month: 'short' }),
  longDay: (d: Date) => d.toLocaleDateString(dateLocale, { weekday: 'long', day: 'numeric', month: 'long' }),
  date: (d: Date) => d.toLocaleDateString(dateLocale, { day: 'numeric', month: 'short', year: 'numeric' }),
  time: (d: Date) => d.toLocaleTimeString(dateLocale, { hour: '2-digit', minute: '2-digit', hour12: false }),
}

export type { MessageKey }
