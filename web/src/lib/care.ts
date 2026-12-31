// Plain rules that turn raw logs into what the Today screen shows. No AI here:
// every flag must be explainable in one sentence.

import type { DoseRecord, DoseStatus, EventData, SymptomData, TimelineItem } from './api'
import { addDays, atTime, dayKey, parseStamp, patientNow } from './time'
import { t, type MessageKey } from '../i18n'

export type SlotPart = 'morning' | 'afternoon' | 'evening' | 'night'

export function slotPart(hhmm: string): SlotPart {
  const h = Number(hhmm.split(':')[0])
  if (h < 12) return 'morning'
  if (h < 17) return 'afternoon'
  if (h < 21) return 'evening'
  return 'night'
}

export const slotLabel = (hhmm: string) => t(`today.slot.${slotPart(hhmm)}` as MessageKey)

export function parseMeta(e: EventData): Record<string, unknown> {
  if (!e.metadata) return {}
  try {
    const m = JSON.parse(e.metadata)
    return m && typeof m === 'object' ? m : {}
  } catch {
    return {}
  }
}

// ---------- schedules in words ----------

export interface Schedule {
  time_schedule?: string[]
  repeat?: string
  weekdays?: number[]
  end_date?: string
  food?: string
}

/** The same words as `describe` in backend/core/doses.py, shown before saving. "Every day" is always spelled out. */
export function describeSchedule(m: Schedule): string {
  const and = (list: string[]) => list.join(` ${t('word.and')} `)
  const times = and([...new Set(m.time_schedule ?? [])].sort())
  let words: string
  if (m.repeat === 'as_needed') words = t('schedule.asNeeded')
  else if (!times) words = t('schedule.none')
  else if (m.repeat === 'weekdays')
    words = t('schedule.weekdays', { days: and([...(m.weekdays ?? [])].sort().map((d) => t(`day.full.${d}` as MessageKey))), times })
  else words = t('schedule.daily', { times })
  if (m.end_date) {
    const [y, mo, d] = m.end_date.slice(0, 10).split('-').map(Number)
    words += t('schedule.until', { date: new Date(y, mo - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) })
  }
  if (m.food) words += t(`schedule.${m.food}` as MessageKey)
  return words
}

// ---------- dose slots ----------

export type SlotState = 'done' | 'late' | 'due' | 'upcoming'

export interface Slot {
  time: string
  doses: DoseRecord[]
  state: SlotState
}

const LATE_AFTER_MIN = 60

/** A person has said what happened. "No reply" and "not asked" are not answers. */
export const isAnswered = (s: DoseStatus) => s === 'taken' || s === 'skipped' || s === 'not_sure'

/** Groups today's dose records by time. The records come from the backend; nothing is worked out from logs here. */
export function buildSlots(doses: DoseRecord[], now = patientNow()): Slot[] {
  const byTime = new Map<string, DoseRecord[]>()
  for (const d of doses) {
    if (d.date !== dayKey(now)) continue
    if (!byTime.has(d.time)) byTime.set(d.time, [])
    byTime.get(d.time)!.push(d)
  }
  return [...byTime.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([time, list]) => {
      const minutesLate = (now.getTime() - atTime(time, now).getTime()) / 60000
      const state: SlotState = list.every((d) => isAnswered(d.status))
        ? 'done'
        : minutesLate > LATE_AFTER_MIN
          ? 'late'
          : minutesLate > -90
            ? 'due'
            : 'upcoming'
      return { time, doses: list, state }
    })
}

export function nextSlot(slots: Slot[]): Slot | undefined {
  return slots.find((s) => s.state === 'due' || s.state === 'upcoming') ?? slots.find((s) => s.state === 'late')
}

// ---------- side-effect explanations ----------

const norm = (s: string) =>
  s
    .toLowerCase()
    .replace(/\(.*?\)/g, '')
    .replace(/[^a-z\s]/g, '')
    .trim()

export function matchesEffect(symptom: string, effect: string): boolean {
  const a = norm(symptom)
  const b = norm(effect)
  if (!a || !b) return false
  return a === b || a.includes(b) || b.includes(a)
}

/** Medicines that list this symptom as a possible side effect. */
export function explainSymptom(symptom: string, effects: Record<string, string[]>): string[] {
  return Object.entries(effects)
    .filter(([, list]) => list.some((e) => matchesEffect(symptom, e)))
    .map(([med]) => med)
}

export const capitalise = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s)

// ---------- attention ----------

export type WhyKind = 'sideEffect' | 'repeat' | 'late' | 'missed' | 'incident' | 'severe'

export interface Why {
  kind: WhyKind
  label: string
  body: string
  med?: string
}

export interface AttentionItem {
  id: string
  title: string
  /** One sentence about the person, used as the Today headline when this item comes first. */
  headline: string
  detail: string
  why: Why[]
  action?: 'report' | 'slot'
  slotTime?: string
}

export function buildAttention(opts: {
  slots: Slot[]
  timeline: TimelineItem[]
  effects: Record<string, string[]>
  patientName: string
  now?: Date
}): AttentionItem[] {
  const { slots, timeline, effects, patientName } = opts
  const now = opts.now ?? patientNow()
  const items: AttentionItem[] = []
  const weekAgo = addDays(now, -7)
  const recent = timeline.filter((i) => parseStamp(i.timestamp) >= weekAgo)
  const firstName = patientName.split(' ')[0]

  // Severe symptoms in the last 2 days.
  const twoDays = addDays(now, -2)
  for (const i of recent) {
    if (i.type !== 'symptom') continue
    const sev = (i.data.severity ?? '').toLowerCase()
    if ((sev === 'severe' || sev === 'critical') && parseStamp(i.timestamp) >= twoDays) {
      items.push({
        id: `severe-${i.timestamp}-${i.data.name}`,
        title: t('attention.severe', { symptom: capitalise(i.data.name), severity: t(`severity.${sev}` as MessageKey) }),
        headline: t('headline.severe', { name: firstName, symptom: i.data.name.toLowerCase(), severity: t(`severity.${sev}` as MessageKey) }),
        detail: t('attention.incident.detail', { when: dayKeyLabel(i.timestamp, now), who: i.data.logged_by || t('feed.unknown') }),
        why: [{ kind: 'severe', label: t('attention.why'), body: t('why.severe.long') }],
        action: 'report',
      })
    }
  }

  // Safety incidents in the last 7 days.
  for (const i of recent) {
    if (i.type !== 'event' || i.data.type !== 'safety_incident') continue
    items.push({
      id: `incident-${i.timestamp}`,
      title: t('attention.incident', { what: i.data.description ?? '' }),
      headline: t('headline.incident', { name: firstName, when: dayKeyLabel(i.timestamp, now) }),
      detail: t('attention.incident.detail', { when: dayKeyLabel(i.timestamp, now), who: i.data.logged_by || t('feed.unknown') }),
      why: [{ kind: 'incident', label: t('attention.why'), body: t('why.incident.long') }],
      action: 'report',
    })
  }

  const late = slots.filter((x) => x.state === 'late')
  if (late.length) {
    const open = late.flatMap((s) => s.doses.filter((d) => !isAnswered(d.status)))
    items.push({
      id: 'late-doses',
      title:
        late.length === 1
          ? t('attention.lateDoses', { slot: slotLabel(late[0].time) })
          : t('attention.lateDoses.many', { count: open.length }),
      headline:
        open.length === 1
          ? t('headline.lateOne', { name: firstName, med: open[0].label })
          : t('headline.late', { name: firstName, count: open.length }),
      detail: late
        .map((s) =>
          t('attention.lateDoses.detail', {
            meds: s.doses.filter((d) => !isAnswered(d.status)).map((d) => d.label).join(', '),
            time: s.time,
          }),
        )
        .join(' '),
      why: [{ kind: 'late', label: t('attention.why'), body: t('why.late.long') }],
      action: 'slot',
      slotTime: late[0].time,
    })
  }

  // Symptoms repeated 3+ times in two weeks.
  const fortnight = addDays(now, -14)
  const groups = new Map<string, SymptomData[]>()
  for (const i of timeline) {
    if (parseStamp(i.timestamp) < fortnight) continue
    if (i.type !== 'symptom') continue
    const key = norm(i.data.name)
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(i.data)
  }
  for (const [, list] of groups) {
    if (list.length < 3) continue
    const last = list.reduce((a, b) => (parseStamp(a.timestamp) > parseStamp(b.timestamp) ? a : b))
    const name = capitalise(last.name)
    const why: Why[] = explainSymptom(last.name, effects).map((med) => ({
      kind: 'sideEffect',
      label: t('why.sideEffect', { med }),
      body: t('why.sideEffect.long', { symptom: name, med, name: firstName }),
      med,
    }))
    why.push({ kind: 'repeat', label: t('attention.why'), body: t('why.repeat.long', { count: list.length }) })
    items.push({
      id: `repeat-${norm(last.name)}`,
      title: t('attention.repeat', { symptom: name, count: list.length }),
      headline: t('headline.repeat', { name: firstName, symptom: last.name.toLowerCase(), count: list.length }),
      detail: t('attention.repeat.detail', { when: dayKeyLabel(last.timestamp, now), who: last.logged_by || t('feed.unknown') }),
      why,
      action: 'report',
    })
  }

  // Doses someone said were not taken, in the last 7 days. Unanswered doses are never counted here.
  const missed = recent.filter(
    (i): i is Extract<TimelineItem, { type: 'event' }> => i.type === 'event' && (i.data.type === 'medication_skipped' || i.data.type === 'medication_missed'),
  )
  if (missed.length >= 2) {
    const counts = new Map<string, number>()
    for (const m of missed) {
      const meta = parseMeta(m.data)
      const key = `${meta.medication ?? ''}|${meta.scheduled ?? ''}`
      counts.set(key, (counts.get(key) ?? 0) + 1)
    }
    const [top] = [...counts.entries()].sort((a, b) => b[1] - a[1])
    const [med, time] = top[0].split('|')
    items.push({
      id: 'missed-week',
      title: t('attention.missed', { count: missed.length }),
      headline: t('headline.missed', { name: firstName, count: missed.length }),
      detail: med ? t('attention.missed.detail', { med, time: time || '—' }) : '',
      why: [{ kind: 'missed', label: t('attention.why'), body: t('why.missed.long') }],
      action: 'report',
    })
  }

  return items
}

function dayKeyLabel(stamp: string, now: Date) {
  const d = parseStamp(stamp)
  const yesterday = addDays(now, -1)
  if (dayKey(d) === dayKey(now)) return `${t('feed.today').toLowerCase()} ${d.toTimeString().slice(0, 5)}`
  if (dayKey(d) === dayKey(yesterday)) return `${t('feed.yesterday').toLowerCase()} ${d.toTimeString().slice(0, 5)}`
  return d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
}

// ---------- feed ----------

export type FeedKind =
  | 'symptom'
  | 'dose'
  | 'skipped'
  | 'not_sure'
  | 'no_reply'
  | 'not_asked'
  | 'unread'
  | 'measurement'
  | 'doctor_visit'
  | 'safety_incident'
  | 'question'
  | 'note'
export type FeedFilter = 'all' | 'symptoms' | 'doses' | 'notes'

export interface FeedEntry {
  id: string
  kind: FeedKind
  who: string
  at: Date
  text: string
  severity?: string
  symptom?: string
  meds?: string[]
  alert?: string
}

export function feedKindOf(i: TimelineItem): FeedKind {
  if (i.type === 'symptom') return 'symptom'
  switch (i.data.type) {
    case 'medication_taken':
      return 'dose'
    case 'medication_missed':
    case 'medication_skipped':
      return 'skipped'
    case 'medication_not_sure':
      return 'not_sure'
    case 'medication_no_reply':
      return 'no_reply'
    case 'unread_message':
      return 'unread'
    case 'question':
    case 'measurement':
    case 'doctor_visit':
    case 'safety_incident':
      return i.data.type
    default:
      return 'note'
  }
}

const DOSE_KINDS = new Set<FeedKind>(['dose', 'skipped', 'not_sure', 'no_reply', 'not_asked'])

export function inFilter(kind: FeedKind, f: FeedFilter) {
  if (f === 'all') return true
  if (f === 'symptoms') return kind === 'symptom'
  const dose = DOSE_KINDS.has(kind)
  return f === 'doses' ? dose : !dose && kind !== 'symptom'
}

function doseText(kind: FeedKind, meds: string[], slot: string): string {
  if (kind === 'dose' && meds.length > 1) return t('feed.dosesTaken', { count: meds.length, slot: slot ? slotLabel(slot).toLowerCase() : '' }).replace('  ', ' ')
  return t(`feed.${kind}` as MessageKey, { meds: meds.join(', '), time: slot })
}

/** Doses the reminder never reached, one line per time. They have no log entry, because nobody did anything. */
export function notAskedEntries(doses: DoseRecord[], today = dayKey(patientNow())): FeedEntry[] {
  const groups = new Map<string, FeedEntry>()
  for (const d of doses) {
    if (d.status !== 'not_asked' || d.date >= today) continue
    const key = `na-${d.date}-${d.time}`
    const g = groups.get(key) ?? { id: key, kind: 'not_asked' as const, who: '', at: parseStamp(d.due), meds: [], text: '' }
    g.meds!.push(d.label)
    g.text = doseText('not_asked', g.meds!, d.time)
    groups.set(key, g)
  }
  return [...groups.values()]
}

/** Collapses each person's doses for one slot into a single line. */
export function buildFeed(timeline: TimelineItem[]): FeedEntry[] {
  const out: FeedEntry[] = []
  const doseGroups = new Map<string, FeedEntry>()
  const sorted = [...timeline].sort((a, b) => b.timestamp.localeCompare(a.timestamp))
  for (const i of sorted) {
    const kind = feedKindOf(i)
    const at = parseStamp(i.timestamp)
    const who = i.data.logged_by || ''
    if (i.type === 'symptom') {
      out.push({
        id: `s-${i.timestamp}-${i.data.name}`,
        kind,
        who,
        at,
        text: i.data.description || capitalise(i.data.name),
        severity: i.data.severity,
        symptom: i.data.name,
      })
      continue
    }
    const meta = parseMeta(i.data)
    if (DOSE_KINDS.has(kind)) {
      const slot = typeof meta.scheduled === 'string' ? meta.scheduled : ''
      const key = `${kind}|${meta.date ?? dayKey(at)}|${slot || at.getHours()}|${who}`
      const med = String(meta.medication ?? i.data.description ?? '')
      let g = doseGroups.get(key)
      if (!g) {
        g = { id: `d-${key}`, kind, who, at, meds: [], text: '' }
        doseGroups.set(key, g)
        out.push(g)
      }
      g.meds!.push(med)
      if (at > g.at) g.at = at
      g.text = doseText(kind, g.meds!, slot)
      continue
    }
    out.push({
      id: `e-${i.timestamp}-${i.data.type}-${who}`,
      kind,
      who,
      at,
      text: i.data.description || '',
      alert: i.data.alert_level,
    })
  }
  out.forEach((e, i) => (e.id = `${e.id}-${i}`))
  return out.sort((a, b) => b.at.getTime() - a.at.getTime())
}

export function lastUpdate(timeline: TimelineItem[]): { at: Date; who: string } | undefined {
  let best: TimelineItem | undefined
  for (const i of timeline) if (!best || i.timestamp > best.timestamp) best = i
  return best ? { at: parseStamp(best.timestamp), who: best.data.logged_by || '' } : undefined
}

/** symptom (normalised) -> times logged in the 14 days before `now` */
export function repeatCounts(timeline: TimelineItem[], now = patientNow()): Record<string, number> {
  const since = addDays(now, -14)
  const out: Record<string, number> = {}
  for (const i of timeline) {
    if (i.type !== 'symptom' || parseStamp(i.timestamp) < since) continue
    const k = norm(i.data.name)
    out[k] = (out[k] ?? 0) + 1
  }
  return out
}

export const symptomKey = (s: string) => norm(s)
