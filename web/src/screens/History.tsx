import { useMemo, useState } from 'react'
import { t, fmt, type MessageKey } from '../i18n'
import { buildFeed, inFilter, repeatCounts, type FeedEntry, type FeedFilter } from '../lib/care'
import { firstName, useMedications, useSession, useSideEffects, useTimeline } from '../lib/session'
import { dayKey, dayLabel } from '../lib/time'
import { EntryChips } from '../components/Feed'
import { Avatar, ErrorNotice, Loading } from '../components/ui'

const RANGES = [7, 14, 30, 90]
const FILTERS: [FeedFilter, MessageKey][] = [
  ['all', 'feed.all'],
  ['symptoms', 'feed.symptoms'],
  ['doses', 'feed.doses'],
  ['notes', 'feed.notes'],
]

export function History() {
  const { patient, patientId } = useSession()
  const [days, setDays] = useState(14)
  const [filter, setFilter] = useState<FeedFilter>('all')
  const timeline = useTimeline(patientId, days)
  const meds = useMedications(patientId)
  const effects = useSideEffects(meds.data)
  const repeats = useMemo(() => repeatCounts(timeline.data ?? []), [timeline.data])

  const groups = useMemo(() => {
    const out: { key: string; label: string; items: FeedEntry[] }[] = []
    for (const e of buildFeed(timeline.data ?? []).filter((x) => inFilter(x.kind, filter))) {
      const k = dayKey(e.at)
      let g = out[out.length - 1]
      if (!g || g.key !== k) {
        g = { key: k, label: dayLabel(e.at), items: [] }
        out.push(g)
      }
      g.items.push(e)
    }
    return out
  }, [timeline.data, filter])

  return (
    <>
      <header className="page-head">
        <h1 className="h1">{t('history.title')}</h1>
        <p className="lead">{t('history.sub', { name: firstName(patient) })}</p>
      </header>
      <div className="toolbar" style={{ marginBottom: 20, justifyContent: 'space-between' }}>
        <div className="segmented" role="group" aria-label={t('feed.filter')}>
          {FILTERS.map(([f, k]) => (
            <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
              {t(k)}
            </button>
          ))}
        </div>
        <div className="segmented" role="group" aria-label={t('history.range')}>
          {RANGES.map((r) => (
            <button key={r} aria-pressed={days === r} onClick={() => setDays(r)}>
              {t('history.days', { count: r })}
            </button>
          ))}
        </div>
      </div>
      {timeline.error ? (
        <ErrorNotice error={timeline.error} onRetry={() => void timeline.refetch()} />
      ) : timeline.isLoading ? (
        <Loading lines={5} />
      ) : groups.length === 0 ? (
        <div className="empty">{t('history.empty')}</div>
      ) : (
        groups.map((g) => (
          <section className="day-group" key={g.key} aria-label={g.label}>
            <h2>{g.label}</h2>
            <div className="entries">
              {g.items.map((e) => (
                <div className="row" key={e.id}>
                  <time dateTime={e.at.toISOString()}>{fmt.time(e.at)}</time>
                  <Avatar name={e.who} size="sm" />
                  <div className="row-body">
                    <p>
                      <b>{e.who || t('feed.unknown')}</b> <span className="muted">· {e.text}</span>
                    </p>
                    <EntryChips entry={e} effects={effects} repeats={repeats} />
                  </div>
                </div>
              ))}
            </div>
          </section>
        ))
      )}
    </>
  )
}
