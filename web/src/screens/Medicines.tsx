import { useMemo, useState } from 'react'
import { useMutation, useQueries, useQueryClient } from '@tanstack/react-query'
import { Camera, Info, Plus, TriangleAlert, X } from 'lucide-react'
import { t } from '../i18n'
import { api, type Medication } from '../lib/api'
import { matchesEffect } from '../lib/care'
import { firstName, useMedications, useSession, useSideEffects, useTimeline } from '../lib/session'
import { Dialog, ErrorNotice, Loading, Sheet, errorText } from '../components/ui'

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

      {adding && <AddMedicine patientId={patientId!} onClose={() => setAdding(false)} />}
    </>
  )
}

function MedCard({ med, effects, recent, patientId }: { med: Medication; effects: string[]; recent: string[]; patientId: string }) {
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState(false)
  const remove = useMutation({
    mutationFn: () => api.removeMedication(patientId, med.name),
    onSuccess: () => {
      setConfirm(false)
      void qc.invalidateQueries({ queryKey: ['meds', patientId] })
    },
  })
  return (
    <article className="med">
      <div className="med-head">
        <h2 className="med-name">{med.name}</h2>
        {med.dosage && <span className="med-dose">{med.dosage}</span>}
      </div>
      <dl>
        <dt>{t('meds.times')}</dt>
        <dd>
          {med.time_schedule?.length ? (
            <span className="med-times">
              {med.time_schedule.map((tm) => (
                <span key={tm} className="chip chip--plain">
                  {tm}
                </span>
              ))}
              {med.frequency && <span className="meta" style={{ alignSelf: 'center' }}>{med.frequency}</span>}
            </span>
          ) : (
            <span className="muted">{med.frequency || t('meds.noTimes')}</span>
          )}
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
        <span />
        <button className="btn btn--ghost btn--small" onClick={() => setConfirm(true)}>
          {t('meds.remove')}
        </button>
      </div>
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

function AddMedicine({ patientId, onClose }: { patientId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({ name: '', dosage: '', frequency: '', purpose: '', prescribing_doctor: '' })
  const [times, setTimes] = useState<string[]>([])
  const [newTime, setNewTime] = useState('08:00')
  const [photo, setPhoto] = useState<'idle' | 'reading' | 'done' | 'failed'>('idle')
  const [missingName, setMissingName] = useState(false)

  const save = useMutation({
    mutationFn: () =>
      api.addMedication(patientId, {
        name: form.name.trim(),
        dosage: form.dosage.trim(),
        frequency: form.frequency.trim(),
        purpose: form.purpose.trim(),
        prescribing_doctor: form.prescribing_doctor.trim() || undefined,
        time_schedule: [...times].sort(),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['meds', patientId] })
      onClose()
    },
  })

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const readPhoto = async (file?: File) => {
    if (!file) return
    setPhoto('reading')
    try {
      const d = await api.readPrescription(file)
      setForm((f) => ({
        name: d.medication_name || f.name,
        dosage: d.dosage || f.dosage,
        frequency: d.frequency || f.frequency,
        purpose: f.purpose,
        prescribing_doctor: d.prescribing_doctor || f.prescribing_doctor,
      }))
      setPhoto('done')
    } catch {
      setPhoto('failed')
    }
  }

  return (
    <Sheet title={t('meds.form.title')} onClose={onClose}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          if (!form.name.trim()) {
            setMissingName(true)
            return
          }
          save.mutate()
        }}
      >
        <label className="upload">
          <Camera size={22} aria-hidden="true" />
          <span style={{ flex: 1 }}>{photo === 'reading' ? t('meds.form.photo.reading') : t('meds.form.photo')}</span>
          <input type="file" accept="image/*" capture="environment" onChange={(e) => void readPhoto(e.target.files?.[0])} disabled={photo === 'reading'} />
        </label>
        {photo === 'done' && <p className="notice notice--care">{t('meds.form.photo.done')}</p>}
        {photo === 'failed' && <p className="notice notice--error">{t('meds.form.photo.failed')}</p>}

        <div className="field">
          <label htmlFor="m-name">{t('meds.form.name')}</label>
          <input
            id="m-name"
            className="input"
            value={form.name}
            onChange={(e) => {
              setMissingName(false)
              set('name')(e)
            }}
            aria-invalid={missingName}
            aria-describedby={missingName ? 'm-name-err' : undefined}
            data-autofocus
          />
          {missingName && (
            <span id="m-name-err" className="hint" style={{ color: 'var(--urgent)' }}>
              {t('meds.form.required')}
            </span>
          )}
        </div>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="m-dose">{t('meds.form.dosage')}</label>
            <input id="m-dose" className="input" value={form.dosage} onChange={set('dosage')} placeholder={t('meds.form.dosage.hint')} />
          </div>
          <div className="field">
            <label htmlFor="m-freq">{t('meds.form.frequency')}</label>
            <input id="m-freq" className="input" value={form.frequency} onChange={set('frequency')} placeholder={t('meds.form.frequency.hint')} />
          </div>
        </div>
        <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend style={{ fontWeight: 640, marginBottom: 6 }}>{t('meds.form.times')}</legend>
          <div className="times-edit">
            {times.map((tm) => (
              <span className="time-tag" key={tm}>
                {tm}
                <button type="button" onClick={() => setTimes((x) => x.filter((y) => y !== tm))} aria-label={t('meds.form.removeTime', { time: tm })}>
                  <X size={16} aria-hidden="true" />
                </button>
              </span>
            ))}
            <input type="time" className="input" style={{ width: 130 }} value={newTime} onChange={(e) => setNewTime(e.target.value)} aria-label={t('meds.form.addTime')} />
            <button type="button" className="btn" onClick={() => newTime && !times.includes(newTime) && setTimes((x) => [...x, newTime].sort())}>
              <Plus size={18} aria-hidden="true" />
              {t('meds.form.addTime')}
            </button>
          </div>
        </fieldset>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="m-purpose">{t('meds.form.purpose')}</label>
            <input id="m-purpose" className="input" value={form.purpose} onChange={set('purpose')} />
          </div>
          <div className="field">
            <label htmlFor="m-doc">{t('meds.form.doctor')}</label>
            <input id="m-doc" className="input" value={form.prescribing_doctor} onChange={set('prescribing_doctor')} />
          </div>
        </div>
        <p className="notice">
          <Info size={18} aria-hidden="true" />
          {t('meds.form.note')}
        </p>
        {save.error && <p className="notice notice--error">{t('meds.form.failed', { detail: errorText(save.error) })}</p>}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>
            {t('meds.form.cancel')}
          </button>
          <button className="btn btn--ink" disabled={save.isPending}>
            {save.isPending ? t('meds.form.saving') : t('meds.form.save')}
          </button>
        </div>
      </form>
    </Sheet>
  )
}
