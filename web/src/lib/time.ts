import { fmt, t } from '../i18n'

// Every time in the app is shown on the PATIENT's clock, because the person reading may be in
// another country. A moment is turned into a Date whose local fields (hours, day...) read as the
// patient's clock does, so the rest of the app can use ordinary Date methods.
let zone = 'Asia/Kolkata'
let parts = formatter(zone)

function formatter(tz: string) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: tz, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric',
  })
}

export function setZone(tz?: string) {
  const next = tz || 'Asia/Kolkata'
  if (next === zone) return
  parts = formatter(next)
  zone = next
}

export function onPatientClock(moment: Date): Date {
  const p: Record<string, number> = {}
  for (const x of parts.formatToParts(moment)) p[x.type] = Number(x.value)
  return new Date(p.year, p.month - 1, p.day, p.hour, p.minute, p.second)
}

/** Now, on the patient's clock. Use this instead of `new Date()`. */
export const patientNow = () => onPatientClock(new Date())

/** Reads a saved time such as 2026-12-31T08:00:00.000000000+05:30 */
export function parseStamp(stamp: string): Date {
  const trimmed = stamp.replace(/(\.\d{3})\d+/, '$1')
  if (!/(Z|[+-]\d\d:?\d\d)$/.test(trimmed)) return new Date(trimmed.slice(0, 19))
  return onPatientClock(new Date(trimmed))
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

export function dayLabel(d: Date, now = patientNow()): string {
  if (isSameDay(d, now)) return t('feed.today')
  if (isSameDay(d, addDays(now, -1))) return t('feed.yesterday')
  return fmt.day(d)
}

/** "20:45", "Yesterday 20:45" or "Tue, 29 Dec 20:45" */
export function whenLabel(d: Date, now = patientNow()): string {
  if (isSameDay(d, now)) return fmt.time(d)
  return `${dayLabel(d, now)} ${fmt.time(d)}`
}

export function agoLabel(d: Date, now = patientNow()): string {
  const mins = Math.round((now.getTime() - d.getTime()) / 60000)
  if (mins < 2) return t('time.justNow')
  if (mins < 60) return t('time.minutes', { count: mins })
  if (mins < 24 * 60 && isSameDay(d, now)) return t('time.hours', { count: Math.round(mins / 60) })
  return whenLabel(d, now)
}

/** "08:00" today as a Date */
export function atTime(hhmm: string, day = patientNow()): Date {
  const [h, m] = hhmm.split(':').map(Number)
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), h || 0, m || 0)
}

export function isoDate(d: Date): string {
  return dayKey(d)
}
