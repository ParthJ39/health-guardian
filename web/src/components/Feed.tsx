import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { t, type MessageKey } from '../i18n'
import type { TimelineItem } from '../lib/api'
import { buildFeed, capitalise, explainSymptom, inFilter, repeatCounts, symptomKey, type FeedEntry, type FeedFilter } from '../lib/care'
import { firstName, useSession } from '../lib/session'
import { dayKey, dayLabel, whenLabel } from '../lib/time'
import { Avatar } from './ui'
import { WhyChip } from './Why'
import { ComposerBox } from './Composer'

const FILTERS: FeedFilter[] = ['all', 'symptoms', 'doses', 'notes']
const filterKey: Record<FeedFilter, MessageKey> = {
  all: 'feed.all',
  symptoms: 'feed.symptoms',
  doses: 'feed.doses',
  notes: 'feed.notes',
}

export function EntryChips({
  entry,
  effects,
  repeats = {},
}: {
  entry: FeedEntry
  effects: Record<string, string[]>
  repeats?: Record<string, number>
}) {
  const { patient } = useSession()
  const chips = []
  if (entry.kind === 'symptom' && entry.symptom) {
    chips.push(
      <span key="k" className="chip">
        {capitalise(entry.symptom)}
        {entry.severity ? ` · ${t(`severity.${entry.severity}` as MessageKey)}` : ''}
      </span>,
    )
    const times = repeats[symptomKey(entry.symptom)] ?? 0
    if (times >= 3) {
      chips.push(
        <WhyChip
          key="repeat"
          why={{ kind: 'repeat', label: t('why.repeatChip', { count: times }), body: t('why.repeat.long', { count: times }) }}
        />,
      )
    }
    for (const med of explainSymptom(entry.symptom, effects)) {
      chips.push(
        <WhyChip
          key={med}
          why={{
            kind: 'sideEffect',
            med,
            label: t('why.sideEffect', { med }),
            body: t('why.sideEffect.long', { symptom: capitalise(entry.symptom), med, name: firstName(patient) }),
          }}
        />,
      )
    }
  } else if (entry.kind === 'skipped') {
    chips.push(
      <WhyChip key="k" why={{ kind: 'missed', label: t('kind.skipped'), body: t('why.missed.long') }} />,
    )
  } else if (entry.kind === 'safety_incident') {
    chips.push(
      <WhyChip key="k" why={{ kind: 'incident', label: t('kind.safety_incident'), body: t('why.incident.long') }} />,
    )
  } else if (entry.kind === 'no_reply' || entry.kind === 'not_asked' || entry.kind === 'unread') {
    chips.push(
      <WhyChip
        key="k"
        why={{ kind: 'late', label: t(`kind.${entry.kind}` as MessageKey), body: t(`why.${entry.kind}` as MessageKey) }}
      />,
    )
  } else if (entry.kind !== 'dose') {
    chips.push(
      <span key="k" className={`chip${entry.kind === 'doctor_visit' ? ' chip--care' : ''}`}>
        {t(`kind.${entry.kind}` as MessageKey)}
      </span>,
    )
  }
  return chips.length ? <div className="bubble-chips">{chips}</div> : null
}

/** "No reply" and "not asked" are not something a person did. */
// eslint-disable-next-line react/only-export-components
export const whoLabel = (e: FeedEntry) =>
  e.kind === 'no_reply' || e.kind === 'not_asked' ? t('feed.reminder') : e.who || t('feed.unknown')

export function FeedRow({
  entry,
  effects,
  repeats,
}: {
  entry: FeedEntry
  effects: Record<string, string[]>
  repeats: Record<string, number>
}) {
  const quiet = entry.kind === 'dose' || entry.kind === 'no_reply'
  const urgent = entry.kind === 'safety_incident' || entry.alert === 'critical'
  return (
    <article className={`entry${quiet ? ' entry--quiet' : ''}${urgent ? ' entry--urgent' : ''}`}>
      <Avatar name={entry.who} />
      <div className="bubble">
        <div className="bubble-head">
          <b>{whoLabel(entry)}</b>
          <time dateTime={entry.at.toISOString()}>{whenLabel(entry.at)}</time>
        </div>
        <p>{entry.text}</p>
        <EntryChips entry={entry} effects={effects} repeats={repeats} />
      </div>
    </article>
  )
}

export function CareFeed({
  timeline,
  effects,
  loading,
}: {
  timeline: TimelineItem[]
  effects: Record<string, string[]>
  loading: boolean
}) {
  const [filter, setFilter] = useState<FeedFilter>('all')
  const repeats = useMemo(() => repeatCounts(timeline), [timeline])
  const entries = useMemo(() => buildFeed(timeline).filter((e) => inFilter(e.kind, filter)), [timeline, filter])
  const days = useMemo(() => {
    const out: { key: string; label: string; items: FeedEntry[] }[] = []
    for (const e of entries) {
      const k = dayKey(e.at)
      let g = out[out.length - 1]
      if (!g || g.key !== k) {
        g = { key: k, label: dayLabel(e.at), items: [] }
        out.push(g)
      }
      g.items.push(e)
    }
    return out
  }, [entries])

  return (
    <section className="feed-col" aria-labelledby="feed-title">
      <div className="feed-head">
        <div className="section-head" style={{ margin: 0 }}>
          <h2 className="h2" id="feed-title">
            {t('feed.title')}
          </h2>
          <Link to="/history" className="meta">
            {t('feed.more')}
          </Link>
        </div>
        <div className="segmented" role="group" aria-label={t('feed.filter')}>
          {FILTERS.map((f) => (
            <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
              {t(filterKey[f])}
            </button>
          ))}
        </div>
      </div>
      <div className="feed-scroll">
        {loading ? (
          <div style={{ display: 'grid', gap: 12 }} aria-label={t('state.loading')} role="status">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} style={{ display: 'grid', gridTemplateColumns: '36px 1fr', gap: 12 }}>
                <div className="skeleton" style={{ width: 36, height: 36, borderRadius: '50%' }} />
                <div className="skeleton" style={{ height: 76, borderRadius: 16 }} />
              </div>
            ))}
          </div>
        ) : days.length === 0 ? (
          <div className="empty">
            <b>{t('feed.empty')}</b>
            <span className="muted">{t('feed.empty.hint')}</span>
          </div>
        ) : (
          days.map((d) => (
            <div key={d.key}>
              <h3 className="feed-day">{d.label}</h3>
              {d.items.map((e) => (
                <FeedRow key={e.id} entry={e} effects={effects} repeats={repeats} />
              ))}
            </div>
          ))
        )}
      </div>
      <div className="composer">
        <ComposerBox />
      </div>
    </section>
  )
}
