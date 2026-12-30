import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarHeart, Check, CircleAlert, Clock, Leaf } from 'lucide-react'
import { fmt, t } from '../i18n'
import { api } from '../lib/api'
import { buildAttention, buildSlots, lastUpdate, nextSlot, slotLabel, type AttentionItem, type Slot } from '../lib/care'
import { firstName, useMedications, useSession, useSideEffects, useTimeline } from '../lib/session'
import { addDays, agoLabel, atTime, parseStamp, whenLabel } from '../lib/time'
import { CareFeed } from '../components/Feed'
import { WhyChip } from '../components/Why'
import { Avatar, ErrorNotice, Skeleton } from '../components/ui'

/** The current time, refreshed every minute so late doses appear on their own. */
function useNow() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 60_000)
    return () => clearInterval(id)
  }, [])
  return now
}

export function Today() {
  const { patient, patientId, loggingAs } = useSession()
  const meds = useMedications(patientId)
  const timeline = useTimeline(patientId, 30)
  const effects = useSideEffects(meds.data)
  const now = useNow()
  const [showAll, setShowAll] = useState(false)

  const slots = useMemo(() => buildSlots(meds.data ?? [], timeline.data ?? [], now), [meds.data, timeline.data, now])
  const attention = useMemo(
    () => buildAttention({ slots, timeline: timeline.data ?? [], effects, patientName: patient?.name ?? '', now }),
    [slots, timeline.data, effects, patient?.name, now],
  )
  // The Today feed shows one week; History has the rest.
  const feedItems = useMemo(() => {
    const since = addDays(now, -7)
    return (timeline.data ?? []).filter((i) => parseStamp(i.timestamp) >= since)
  }, [timeline.data, now])
  const next = nextSlot(slots)
  const last = lastUpdate(timeline.data ?? [])
  const loggedToday = last && last.at.toDateString() === now.toDateString()
  const visit = (timeline.data ?? []).find((i) => i.type === 'event' && i.data.type === 'doctor_visit')

  const loading = meds.isLoading || timeline.isLoading
  const first = firstName(patient)
  const title = loading
    ? ''
    : attention.length
      ? attention[0].headline
      : loggedToday
        ? t('headline.calm', { name: first })
        : t('headline.quiet', { name: first })
  const count =
    attention.length === 1
      ? t('today.title.attention.one')
      : attention.length > 1
        ? t('today.title.attention.many', { count: attention.length })
        : ''

  // Open slots first (late, then next, then later), finished ones folded below.
  const openSlots = slots.filter((s) => s.state !== 'done')
  const doneSlots = slots.filter((s) => s.state === 'done')

  return (
    <div className="today">
      <div className="today-left">
        <header className="status">
          {loading ? <Skeleton h={48} w="70%" /> : <h1 className="h1">{title}</h1>}
          <div className="status-sub">
            {count && <span className="status-count">{count}</span>}
            <span>{t('today.sub', { name: patient?.name ?? '', date: fmt.longDay(now) })}</span>
            {last && (
              <>
                <span className="inline-who">
                  <Avatar name={last.who} size="sm" />
                  {t('today.sub.last', { when: agoLabel(last.at, now), who: last.who || t('feed.unknown') })}
                </span>
              </>
            )}
          </div>
        </header>

        {(meds.error || timeline.error) && (
          <ErrorNotice
            error={meds.error || timeline.error}
            onRetry={() => {
              void meds.refetch()
              void timeline.refetch()
            }}
          />
        )}

        {!loading && (
          <section aria-label={t('today.attention')} className="attention attention-section">
            {attention.length ? (
              <>
                {(showAll ? attention : attention.slice(0, 2)).map((a, i) => (
                  <Attention key={a.id} item={a} index={i} />
                ))}
                {attention.length > 2 && (
                  <button className="btn btn--ghost more" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
                    {showAll ? t('today.attention.less') : t('today.attention.more', { count: attention.length - 2 })}
                  </button>
                )}
              </>
            ) : (
              <div className="calm">
                <Leaf size={20} aria-hidden="true" />
                {loggedToday ? t('today.title.calm') : t('feed.empty.hint')}
              </div>
            )}
          </section>
        )}

        <section className="section doses-section" aria-labelledby="doses-title">
          <div className="section-head">
            <h2 className="h2" id="doses-title">
              {t('today.doses')}
            </h2>
            <Link to="/medicines" className="meta">
              {t('nav.medicines')}
            </Link>
          </div>
          {loading ? (
            <div style={{ display: 'grid', gap: 12 }}>
              <Skeleton h={180} r={20} />
              <Skeleton h={120} r={20} />
            </div>
          ) : slots.length === 0 ? (
            <div className="empty">
              <span>{t('today.doses.none')}</span>
              <Link className="btn" to="/medicines">
                {t('today.doses.add')}
              </Link>
            </div>
          ) : (
            <div className="slots">
              {openSlots.map((s) => (
                <SlotCard key={s.time} slot={s} isNext={s === next} patientId={patientId!} loggingAs={loggingAs} />
              ))}
              {doneSlots.length > 0 && (
                <DoneSlots slots={doneSlots} patientId={patientId!} loggingAs={loggingAs} />
              )}
            </div>
          )}
        </section>

        <section className="section panel visit" aria-labelledby="visit-title">
          <div style={{ display: 'grid', gap: 4 }}>
            <h2 className="h2" id="visit-title" style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <CalendarHeart size={20} aria-hidden="true" />
              {t('today.visit')}
            </h2>
            {visit ? (
              <p className="muted">
                <b style={{ color: 'var(--ink)' }}>{whenLabel(parseStamp(visit.timestamp), now)}</b> · {visit.data.description}
              </p>
            ) : (
              <p className="muted">{t('today.visit.none')}</p>
            )}
          </div>
          <Link className="btn" to="/report">
            {t('today.visit.prepare')}
          </Link>
        </section>
      </div>

      <CareFeed timeline={feedItems} effects={effects} loading={timeline.isLoading} />
    </div>
  )
}

function Attention({ item, index }: { item: AttentionItem; index: number }) {
  return (
    <article className="att" style={{ animationDelay: `${index * 40}ms` }}>
      <h3 className="att-title">
        <CircleAlert size={20} aria-hidden="true" />
        <span>{item.title}</span>
      </h3>
      {item.detail && <p className="att-detail">{item.detail}</p>}
      <div className="att-actions">
        {item.why.map((w) => (
          <WhyChip key={w.label} why={w} />
        ))}
        {item.action === 'report' && (
          <Link className="btn btn--small" to="/report">
            {t('attention.addToReport')}
          </Link>
        )}
        {item.action === 'slot' && item.slotTime && (
          <a className="btn btn--small" href={`#slot-${item.slotTime.replace(':', '')}`}>
            {t('today.slot.goTo')}
          </a>
        )}
      </div>
    </article>
  )
}

function SlotCard({ slot, isNext, patientId, loggingAs }: { slot: Slot; isNext: boolean; patientId: string; loggingAs: string }) {
  const qc = useQueryClient()
  const [failed, setFailed] = useState(false)
  const [pending, setPending] = useState<Set<string>>(new Set())
  const mark = useMutation({
    mutationFn: async (names: string[]) => {
      setPending((p) => new Set([...p, ...names]))
      await Promise.all(names.map((n) => api.markTaken(patientId, n, slot.time, loggingAs)))
    },
    onSuccess: () => setFailed(false),
    onError: () => setFailed(true),
    onSettled: async () => {
      await qc.invalidateQueries({ queryKey: ['timeline', patientId] })
      setPending(new Set())
    },
  })
  const open = slot.doses.filter((d) => !d.taken)
  const state = slot.state
  const cls = `slot${isNext && state !== 'done' ? ' slot--next' : ''}${state === 'late' ? ' slot--late' : ''}${state === 'done' ? ' slot--done' : ''}`
  const due = atTime(slot.time)

  return (
    <article className={cls} id={`slot-${slot.time.replace(':', '')}`} aria-labelledby={`slot-h-${slot.time}`}>
      <div className="slot-head">
        <h3 className="slot-time" id={`slot-h-${slot.time}`}>
          {slot.time}
        </h3>
        <span className="slot-name">{slotLabel(slot.time)}</span>
        <span className="slot-state">
          {state === 'done' ? (
            <span className="chip chip--care">
              <Check size={14} aria-hidden="true" />
              {t('today.slot.done')}
            </span>
          ) : state === 'late' ? (
            <span className="chip chip--attention">
              <Clock size={14} aria-hidden="true" />
              {t('today.slot.late', { time: fmt.time(due) })}
            </span>
          ) : isNext ? (
            <span className="slot-badge">{t('today.next')}</span>
          ) : null}
        </span>
      </div>
      {slot.doses.map((d) => {
        const busy = pending.has(d.med.name)
        const checked = !!d.taken || busy
        return (
          <div className="dose" key={d.med.name}>
            <button
              className="check"
              role="checkbox"
              aria-checked={checked}
              aria-label={`${d.med.name} ${d.med.dosage ?? ''}, ${slot.time}`}
              disabled={!!d.taken || busy || mark.isPending}
              onClick={() => mark.mutate([d.med.name])}
            >
              <span>{checked && <Check size={18} strokeWidth={3} aria-hidden="true" />}</span>
            </button>
            <span className="dose-name">
              {d.med.name}
              {d.med.dosage && <small>{d.med.dosage}</small>}
            </span>
            {d.taken ? (
              <span className="dose-who">
                <Avatar name={d.taken.who} size="sm" />
                {t('today.slot.savedBy', { who: d.taken.who || t('feed.unknown'), time: fmt.time(d.taken.at) })}
              </span>
            ) : (
              <span className="dose-who">{t('today.slot.due', { time: slot.time })}</span>
            )}
          </div>
        )
      })}
      {failed && (
        <p className="notice notice--error" role="alert" style={{ margin: '8px 0' }}>
          {t('today.markFailed')}
        </p>
      )}
      {open.length > 1 && (
        <div className="slot-foot">
          <button
            className={`btn ${state === 'late' ? 'btn--attention' : 'btn--care'}`}
            onClick={() => mark.mutate(open.map((d) => d.med.name))}
            disabled={mark.isPending}
          >
            <Check size={18} aria-hidden="true" />
            {t('today.slot.markAll', { count: open.length })}
          </button>
        </div>
      )}
    </article>
  )
}

function DoneSlots({ slots, patientId, loggingAs }: { slots: Slot[]; patientId: string; loggingAs: string }) {
  const [open, setOpen] = useState(false)
  const doses = slots.flatMap((s) => s.doses)
  const people = [...new Set(doses.map((d) => d.taken?.who ?? ''))]
  const lastAt = doses.reduce<Date | undefined>((a, d) => (d.taken && (!a || d.taken.at > a) ? d.taken.at : a), undefined)
  return (
    <>
      <div className="slot slot--done slot-summary">
        <span className="dose-who">
          <Check size={18} aria-hidden="true" color="var(--care)" />
          <span>
            {t('today.slot.summary', { times: slots.map((s) => s.time).join(', '), count: doses.length })}{' '}
            {t('today.slot.summaryBy', { who: people.filter(Boolean).join(', ') || t('feed.unknown') })}
            {lastAt && ` · ${fmt.time(lastAt)}`}
          </span>
          <span className="inline-who">
            {people.map((w) => (
              <Avatar key={w} name={w} size="sm" />
            ))}
          </span>
        </span>
        <button className="btn btn--ghost btn--small" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
          {open ? t('today.slot.hide') : t('today.slot.show')}
        </button>
      </div>
      {open &&
        slots.map((s) => <SlotCard key={s.time} slot={s} isNext={false} patientId={patientId} loggingAs={loggingAs} />)}
    </>
  )
}
