import { useMemo, useState } from 'react'
import { useMutation, useQueries, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, Clock, Pencil, Plus, TriangleAlert } from 'lucide-react'
import { t } from '../i18n'
import { api, type Medication } from '../lib/api'
import { describeSchedule, matchesEffect } from '../lib/care'
import { firstName, useMedications, useReminderPerson, useSession, useSideEffects, useTimeline } from '../lib/session'
import { MedicineForm } from '../components/MedicineForm'
import { Dialog, ErrorNotice, Loading } from '../components/ui'

export function Medicines() {
  const { patient, patientId } = useSession()
  const meds = useMedications(patientId)
  const effects = useSideEffects(meds.data)
  const timeline = useTimeline(patientId, 30)
  const [adding, setAdding] = useState(false)

  const recentSymptoms = useMemo(
    () => (timeline.data ?? []).filter((i) => i.type === 'symptom').map((i) => i.data.name),
    [timeline.data],
  )

  const list = useMemo(() => meds.data ?? [], [meds.data])
  const pairs = useMemo(() => {
    const out: [string, string][] = []
    for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) out.push([list[i].name, list[j].name])
    return out
  }, [list])
  const interactions = useQueries({
    queries: pairs.map(([a, b]) => ({
      queryKey: ['interaction', a, b],
      queryFn: () => api.interaction(a, b),
      staleTime: 60 * 60_000,
    })),
  })
  const found = interactions
    .map((q, i) => ({ pair: pairs[i], data: q.data }))
    .filter((x) => x.data && x.data.severity && x.data.severity !== 'none')

  return (
    <>
      <header className="page-head page-head--row">
        <div style={{ display: 'grid', gap: 8 }}>
          <h1 className="h1">{t('meds.title')}</h1>
          {meds.data && <p className="lead">{t('meds.sub', { count: list.length, name: firstName(patient) })}</p>}
        </div>
        <button className="btn btn--ink" onClick={() => setAdding(true)}>
          <Plus size={20} aria-hidden="true" />
          {t('meds.add')}
        </button>
      </header>

      {meds.error ? (
        <ErrorNotice error={meds.error} onRetry={() => void meds.refetch()} />
      ) : meds.isLoading ? (
        <Loading lines={3} />
      ) : list.length === 0 ? (
        <div className="empty">
          <b>{t('meds.empty')}</b>
          <button className="btn btn--ink" onClick={() => setAdding(true)}>
            <Plus size={20} aria-hidden="true" />
            {t('meds.add')}
          </button>
        </div>
      ) : (
        <>
          <div className="meds">
            {list.map((m) => (
              <MedCard key={m.name} med={m} effects={effects[m.name] ?? []} recent={recentSymptoms} patientId={patientId!} />
            ))}
          </div>

          {list.length > 1 && (
            <section className="section" aria-labelledby="ix-title">
              <h2 className="h2" id="ix-title" style={{ marginBottom: 12 }}>
                {t('meds.interactions')}
              </h2>
              <div className="panel" style={{ display: 'grid', gap: 12 }}>
                {interactions.some((q) => q.isLoading) ? (
                  <div className="skeleton" style={{ height: 24 }} />
                ) : found.length === 0 ? (
                  <p>{t('meds.interactions.none')}</p>
                ) : (
                  found.map(({ pair, data }) => (
                    <div key={pair.join()} className="notice" style={{ background: 'var(--apricot-wash)', color: '#6e3a26' }}>
                      <TriangleAlert size={20} aria-hidden="true" color="var(--apricot-ink)" />
                      <div>
                        <b style={{ color: 'var(--ink)' }}>{t('meds.interactions.found', { a: pair[0], b: pair[1] })}</b>
                        <span> · {data?.severity}</span>
                        {(data?.description || data?.interaction) && <p>{data?.description || data?.interaction}</p>}
                      </div>
                    </div>
                  ))
                )}
                <p className="meta">{t('meds.interactions.source')}</p>
              </div>
            </section>
          )}
        </>
      )}

      {adding && <MedicineForm onClose={() => setAdding(false)} />}
    </>
  )
}

function MedCard({ med, effects, recent, patientId }: { med: Medication; effects: string[]; recent: string[]; patientId: string }) {
  const qc = useQueryClient()
  const { loggingAs } = useSession()
  const reminded = useReminderPerson(patientId)
  const [confirm, setConfirm] = useState(false)
  const [editing, setEditing] = useState(false)
  const pending = med.pending ? { ...med, ...JSON.parse(med.pending) } : undefined
  const logOne = useMutation({
    mutationFn: () => api.logAsNeeded(patientId, med.name, loggingAs),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['timeline', patientId] }),
  })
  const remove = useMutation({
    mutationFn: () => api.removeMedication(patientId, med.name),
    onSuccess: () => {
      setConfirm(false)
      void qc.invalidateQueries({ queryKey: ['meds', patientId] })
      void qc.invalidateQueries({ queryKey: ['doses', patientId] })
    },
  })
  return (
    <article className="med">
      <div className="med-head">
        <h2 className="med-name">{med.label ?? med.name}</h2>
        {med.dosage && <span className="med-dose">{med.dosage}</span>}
      </div>
      {med.confirm && med.confirm !== 'yes' && (reminded || med.confirm !== 'pending') && (
        <p className={`notice${med.confirm.endsWith('disputed') ? ' notice--error' : ''}`}>
          {med.confirm.endsWith('disputed') ? <CircleAlert size={18} aria-hidden="true" /> : <Clock size={18} aria-hidden="true" />}
          <span>
            {t(`meds.confirm.${med.confirm}`, { note: med.confirm_note ?? '', change: pending ? `${pending.dosage}, ${describeSchedule(pending)}` : '' })}
          </span>
        </p>
      )}
      <dl>
        <dt>{t('meds.times')}</dt>
        <dd>
          {med.schedule_text ?? describeSchedule(med)}
        </dd>
        {med.purpose && (
          <>
            <dt>{t('meds.purpose')}</dt>
            <dd>{med.purpose}</dd>
          </>
        )}
        {med.prescribing_doctor && (
          <>
            <dt>{t('meds.doctor')}</dt>
            <dd>{med.prescribing_doctor}</dd>
          </>
        )}
      </dl>
      <div style={{ display: 'grid', gap: 8 }}>
        <span className="meta">{t('meds.sideEffects')}</span>
        {effects.length ? (
          <div className="effects">
            {effects.map((e) => {
              const hit = recent.some((s) => matchesEffect(s, e))
              return (
                <span key={e} className={`chip${hit ? ' chip--attention' : ''}`}>
                  {e}
                  {hit && ` · ${t('meds.sideEffects.matched')}`}
                </span>
              )
            })}
          </div>
        ) : (
          <span className="muted">{t('meds.sideEffects.none')}</span>
        )}
      </div>
      <div className="med-foot">
        {med.repeat === 'as_needed' ? (
          <button className="btn btn--small" onClick={() => logOne.mutate()} disabled={logOne.isPending}>
            {t(logOne.isSuccess ? 'meds.logOne.done' : 'meds.logOne')}
          </button>
        ) : (
          <span />
        )}
        <span style={{ display: 'flex', gap: 8 }}>
          <button className="btn btn--small" onClick={() => setEditing(true)}>
            <Pencil size={16} aria-hidden="true" />
            {t('meds.edit')}
          </button>
          <button className="btn btn--ghost btn--small" onClick={() => setConfirm(true)}>
            {t('meds.remove')}
          </button>
        </span>
      </div>
      {editing && <MedicineForm med={med} onClose={() => setEditing(false)} />}
      {confirm && (
        <Dialog title={t('meds.remove.confirm', { med: med.name })} onClose={() => setConfirm(false)}>
          {remove.error && <p className="notice notice--error">{t('meds.removeFailed', { med: med.name })}</p>}
          <div className="why-actions">
            <button className="btn" onClick={() => setConfirm(false)} data-autofocus>
              {t('meds.remove.no')}
            </button>
            <button className="btn btn--danger" onClick={() => remove.mutate()} disabled={remove.isPending}>
              {t('meds.remove.yes')}
            </button>
          </div>
        </Dialog>
      )}
    </article>
  )
}
