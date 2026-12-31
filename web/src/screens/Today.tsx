import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarHeart, Check, CircleAlert, Clock, Ellipsis, Leaf } from 'lucide-react'
import { fmt, t, type MessageKey } from '../i18n'
import { api, type DoseAnswer, type DoseRecord } from '../lib/api'
import { buildAttention, buildSlots, isAnswered, lastUpdate, nextSlot, slotLabel, type AttentionItem, type Slot } from '../lib/care'
import { firstName, useDoses, useMedications, useReminderPerson, useSession, useSideEffects, useTimeline } from '../lib/session'
import { addDays, agoLabel, isSameDay, parseStamp, patientNow, whenLabel } from '../lib/time'
import { CareFeed } from '../components/Feed'
import { WhyChip } from '../components/Why'
import { Avatar, Dialog, ErrorNotice, Skeleton } from '../components/ui'

/** The current time, refreshed every minute so late doses appear on their own. */
function useNow() {
  const [now, setNow] = useState(patientNow)
  useEffect(() => {
    const id = setInterval(() => setNow(patientNow()), 60_000)
    return () => clearInterval(id)
  }, [])
  return now
}

export function Today() {
  const { patient, patientId, loggingAs } = useSession()
  const meds = useMedications(patientId)
  const timeline = useTimeline(patientId, 30)
  const doses = useDoses(patientId)
  const effects = useSideEffects(meds.data)
  const reminded = useReminderPerson(patientId)
  const now = useNow()
  const [showAll, setShowAll] = useState(false)

  const slots = useMemo(() => buildSlots(doses.data ?? [], now), [doses.data, now])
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
  const loggedToday = last && isSameDay(last.at, now)
  const visit = (timeline.data ?? []).find((i) => i.type === 'event' && i.data.type === 'doctor_visit')

  const loading = meds.isLoading || timeline.isLoading || doses.isLoading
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

        {(meds.error || timeline.error || doses.error) && (
          <ErrorNotice
            error={meds.error || timeline.error || doses.error}
            onRetry={() => {
              void meds.refetch()
              void timeline.refetch()
              void doses.refetch()
            }}
          />
        )}

        {reminded && (reminded.state === 'stopped' || reminded.state === 'blocked') && (
          <p className="notice notice--error" role="status">
            <CircleAlert size={18} aria-hidden="true" />
            <span>
              {t('today.unreachable', { name: reminded.name })} <Link to="/profile">{t('today.unreachable.fix')}</Link>
            </span>
          </p>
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
  const [choosing, setChoosing] = useState<DoseRecord | null>(null)
  const answer = useMutation({
    mutationFn: async ({ ids, status }: { ids: string[]; status: DoseAnswer }) => {
      setPending(new Set(ids))
      await Promise.all(ids.map((id) => api.answerDose(patientId, id, status, loggingAs)))
    },
    onSuccess: () => setFailed(false),
    onError: () => setFailed(true),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['doses', patientId] }),
        qc.invalidateQueries({ queryKey: ['timeline', patientId] }),
      ])
      setPending(new Set())
    },
  })
  const open = slot.doses.filter((d) => !isAnswered(d.status))
  const state = slot.state
  const allTaken = slot.doses.every((d) => d.status === 'taken')
  const cls = `slot${isNext && state !== 'done' ? ' slot--next' : ''}${state === 'late' ? ' slot--late' : ''}${state === 'done' ? ' slot--done' : ''}`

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
              {t(allTaken ? 'today.slot.done' : 'today.slot.answered')}
            </span>
          ) : state === 'late' ? (
            <span className="chip chip--attention">
              <Clock size={14} aria-hidden="true" />
              {t('today.slot.late', { time: slot.time })}
            </span>
          ) : isNext ? (
            <span className="slot-badge">{t('today.next')}</span>
          ) : null}
        </span>
      </div>
      {slot.doses.map((d) => {
        const busy = pending.has(d.id)
        const answered = isAnswered(d.status)
        const checked = d.status === 'taken' || (busy && !answered)
        return (
          <div className="dose" key={d.id}>
            <button
              className="check"
              role="checkbox"
              aria-checked={checked}
              aria-label={`${d.label} ${d.dosage ?? ''}, ${slot.time}`}
              disabled={answered || busy || answer.isPending}
              onClick={() => answer.mutate({ ids: [d.id], status: 'taken' })}
            >
              <span>{checked && <Check size={18} strokeWidth={3} aria-hidden="true" />}</span>
            </button>
            <span className="dose-name">
              {d.label}
              {d.dosage && <small>{d.dosage}</small>}
            </span>
            <span className="dose-who">
              {answered ? (
                <>
                  <Avatar name={d.by ?? ''} size="sm" />
                  {d.status !== 'taken' && <b>{t(`dose.${d.status}` as MessageKey)}</b>}
                  {t('today.slot.savedBy', { who: d.by || t('feed.unknown'), time: d.answered_at ? fmt.time(parseStamp(d.answered_at)) : '' })}
                </>
              ) : d.status === 'waiting' ? (
                t('today.slot.due', { time: slot.time })
              ) : (
                t(`dose.${d.status}` as MessageKey)
              )}
              <button
                className="btn btn--ghost btn--icon btn--small"
                aria-label={t('dose.more', { med: d.label })}
                aria-haspopup="dialog"
                onClick={() => setChoosing(d)}
                disabled={answer.isPending}
              >
                <Ellipsis size={18} aria-hidden="true" />
              </button>
            </span>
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
            onClick={() => answer.mutate({ ids: open.map((d) => d.id), status: 'taken' })}
            disabled={answer.isPending}
          >
            <Check size={18} aria-hidden="true" />
            {t('today.slot.markAll', { count: open.length })}
          </button>
        </div>
      )}
      {choosing && (
        <Dialog title={t('dose.choose', { med: choosing.label, time: choosing.time })} onClose={() => setChoosing(null)}>
          <p className="muted">{t('dose.choose.hint')}</p>
          <div className="answer-list">
            {(['taken', 'skipped', 'not_sure', 'waiting'] as const)
              .filter((s) => s !== choosing.status && (s !== 'waiting' || isAnswered(choosing.status)))
              .map((s) => (
                <button
                  key={s}
                  className="btn"
                  onClick={() => {
                    answer.mutate({ ids: [choosing.id], status: s })
                    setChoosing(null)
                  }}
                >
                  {t(`dose.set.${s}` as MessageKey)}
                </button>
              ))}
          </div>
        </Dialog>
      )}
    </article>
  )
}

function DoneSlots({ slots, patientId, loggingAs }: { slots: Slot[]; patientId: string; loggingAs: string }) {
  const [open, setOpen] = useState(false)
  const doses = slots.flatMap((s) => s.doses)
  const taken = doses.filter((d) => d.status === 'taken').length
  const people = [...new Set(doses.map((d) => d.by ?? ''))]
  const lastAt = doses.map((d) => d.answered_at ?? '').sort().at(-1)
  return (
    <>
      <div className="slot slot--done slot-summary">
        <span className="dose-who">
          <Check size={18} aria-hidden="true" color="var(--care)" />
          <span>
            {t(taken === doses.length ? 'today.slot.summary' : 'today.slot.summaryMixed', {
              times: slots.map((s) => s.time).join(', '),
              count: taken,
              other: doses.length - taken,
            })}{' '}
            {t('today.slot.summaryBy', { who: people.filter(Boolean).join(', ') || t('feed.unknown') })}
            {lastAt && ` · ${fmt.time(parseStamp(lastAt))}`}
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
