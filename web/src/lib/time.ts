import { fmt, t } from '../i18n'

// The backend saves local wall-clock time but labels it UTC (known bug 12).
// Reading only the first 19 characters keeps the time the family actually saw.
export function parseStamp(stamp: string): Date {
  return new Date(stamp.slice(0, 19))
}

export function dayKey(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

export function startOfDay(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate())
}

export function addDays(d: Date, n: number): Date {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}

export function isSameDay(a: Date, b: Date): boolean {
  return dayKey(a) === dayKey(b)
}

export function dayLabel(d: Date, now = new Date()): string {
  if (isSameDay(d, now)) return t('feed.today')
  if (isSameDay(d, addDays(now, -1))) return t('feed.yesterday')
  return fmt.day(d)
}

/** "20:45", "Yesterday 20:45" or "Tue, 29 Dec 20:45" */
export function whenLabel(d: Date, now = new Date()): string {
  if (isSameDay(d, now)) return fmt.time(d)
  return `${dayLabel(d, now)} ${fmt.time(d)}`
}

export function agoLabel(d: Date, now = new Date()): string {
  const mins = Math.round((now.getTime() - d.getTime()) / 60000)
  if (mins < 2) return t('time.justNow')
  if (mins < 60) return t('time.minutes', { count: mins })
  if (mins < 24 * 60 && isSameDay(d, now)) return t('time.hours', { count: Math.round(mins / 60) })
  return whenLabel(d, now)
}

/** "08:00" today as a Date */
export function atTime(hhmm: string, day = new Date()): Date {
  const [h, m] = hhmm.split(':').map(Number)
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), h || 0, m || 0)
}

export function isoDate(d: Date): string {
  return dayKey(d)
}
