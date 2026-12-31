import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { t, type MessageKey } from '../i18n'
import { api, type Patient } from '../lib/api'
import { firstName, useSession } from '../lib/session'
import { USUAL_TIMES } from '../components/MedicineForm'
import { Connections } from '../components/Connections'
import { Avatar, ErrorNotice, Loading, errorText } from '../components/ui'

export function Profile() {
  const { patient, patientId, loggingAs } = useSession()
  const qc = useQueryClient()
  const detail = useQuery({ queryKey: ['patient', patientId], queryFn: () => api.patient(patientId!), enabled: !!patientId })
  const [cond, setCond] = useState('')
  const name = firstName(patient)

  const refresh = () => qc.invalidateQueries({ queryKey: ['patient', patientId] })
  const add = useMutation({
    mutationFn: (c: string) => api.addCondition(patientId!, c),
    onSuccess: () => {
      setCond('')
      void refresh()
    },
  })
  const remove = useMutation({ mutationFn: (c: string) => api.removeCondition(patientId!, c), onSuccess: () => void refresh() })
  const [person, setPerson] = useState('')
  const saved = () => {
    void refresh()
    void qc.invalidateQueries({ queryKey: ['patients'] })
    void qc.invalidateQueries({ queryKey: ['contacts', patientId] })
  }
  const addPerson = useMutation({
    mutationFn: (care_circle: string[]) => api.updatePatient(patientId!, { care_circle }),
    onSuccess: () => {
      setPerson('')
      saved()
    },
  })
  const condError = add.error || remove.error

  const p = detail.data ?? patient
  return (
    <>
      <header className="page-head" style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
        {p && <Avatar name={p.name} size="lg" />}
        <h1 className="h1">{t('profile.title', { name })}</h1>
      </header>
      {detail.error && <ErrorNotice error={detail.error} onRetry={() => void detail.refetch()} />}
      {!p ? (
        <Loading lines={2} />
      ) : (
        <div className="two-col">
          <section className="panel" aria-labelledby="pd">
            <h2 className="h2" id="pd" style={{ marginBottom: 16 }}>
              {t('profile.details')}
            </h2>
            <dl className="kv">
              <dt>{t('new.name')}</dt>
              <dd>{p.name}</dd>
              <dt>{t('profile.age')}</dt>
              <dd>{p.age}</dd>
              <dt>{t('profile.gender')}</dt>
              <dd>{p.gender}</dd>
              <dt>{t('profile.contact')}</dt>
              <dd>{p.emergency_contact ? <a href={`tel:${p.emergency_contact}`}>{p.emergency_contact}</a> : '—'}</dd>
            </dl>
            <EditDetails key={p.id} patient={p} onSaved={saved} />
          </section>

          <section className="panel" aria-labelledby="pc">
            <h2 className="h2" id="pc" style={{ marginBottom: 6 }}>
              {t('profile.circle')}
            </h2>
            <p className="muted" style={{ marginBottom: 8 }}>
              {t('profile.circle.hint', { name })}
            </p>
            {p.care_circle?.length ? (
              <ul className="list">
                {p.care_circle.map((n) => (
                  <li key={n}>
                    <span className="person">
                      <Avatar name={n} />
                      {n}
                    </span>
                    {n === loggingAs && <span className="chip">{t('loggingAs.label')}</span>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">{t('profile.circle.none')}</p>
            )}
            <form
              className="inline-form"
              onSubmit={(e) => {
                e.preventDefault()
                const n = person.trim()
                if (n && !p.care_circle?.includes(n)) addPerson.mutate([...(p.care_circle ?? []), n])
              }}
            >
              <label htmlFor="person" className="sr-only">
                {t('profile.circle.add')}
              </label>
              <input id="person" className="input" value={person} onChange={(e) => setPerson(e.target.value)} placeholder={t('profile.circle.placeholder')} />
              <button className="btn" disabled={!person.trim() || addPerson.isPending}>
                <Plus size={18} aria-hidden="true" />
                {t('profile.circle.add')}
              </button>
            </form>
          </section>

          <Connections />

          <section className="panel" aria-labelledby="pcond" style={{ gridColumn: '1 / -1' }}>
            <h2 className="h2" id="pcond" style={{ marginBottom: 8 }}>
              {t('profile.conditions')}
            </h2>
            {detail.isLoading ? (
              <div className="skeleton" style={{ height: 56 }} />
            ) : detail.data?.conditions?.length ? (
              <ul className="list" style={{ maxWidth: 640 }}>
                {detail.data.conditions.map((c) => (
                  <li key={c.name}>
                    <span>
                      <b>{c.name}</b>
                      {c.description && <span className="muted"> · {c.description}</span>}
                    </span>
                    <button
                      className="btn btn--ghost btn--icon"
                      aria-label={t('profile.conditions.remove', { name: c.name })}
                      onClick={() => remove.mutate(c.name)}
                      disabled={remove.isPending}
                    >
                      <X size={18} aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">{t('profile.conditions.none')}</p>
            )}
            <form
              className="inline-form"
              style={{ maxWidth: 640 }}
              onSubmit={(e) => {
                e.preventDefault()
                if (cond.trim()) add.mutate(cond.trim())
              }}
            >
              <label htmlFor="cond" className="sr-only">
                {t('profile.conditions.add')}
              </label>
              <input id="cond" className="input" value={cond} onChange={(e) => setCond(e.target.value)} placeholder={t('profile.conditions.placeholder')} />
              <button className="btn btn--ink" disabled={!cond.trim() || add.isPending}>
                <Plus size={18} aria-hidden="true" />
                {t('profile.conditions.add')}
              </button>
            </form>
            {condError && (
              <p className="notice notice--error" role="alert" style={{ marginTop: 12 }}>
                {t('profile.conditions.failed', { detail: errorText(condError) })}
              </p>
            )}
          </section>
        </div>
      )}
    </>
  )
}

function EditDetails({ patient, onSaved }: { patient: Patient; onSaved: () => void }) {
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({
    name: patient.name,
    age: String(patient.age),
    emergency_contact: patient.emergency_contact ?? '',
    timezone: patient.timezone ?? 'Asia/Kolkata',
  })
  const [usual, setUsual] = useState(patient.usual_times?.length === 4 ? patient.usual_times : USUAL_TIMES)
  const save = useMutation({
    mutationFn: () => api.updatePatient(patient.id, { ...form, age: Number(form.age), usual_times: usual }),
    onSuccess: () => {
      setOpen(false)
      onSaved()
    },
  })
  if (!open)
    return (
      <button className="btn btn--small" style={{ marginTop: 16 }} onClick={() => setOpen(true)}>
        {t('profile.edit')}
      </button>
    )
  const field = (k: keyof typeof form, label: MessageKey, type = 'text') => (
    <div className="field">
      <label htmlFor={`d-${k}`}>{t(label)}</label>
      <input id={`d-${k}`} type={type} className="input" value={form[k]} onChange={(e) => setForm((f) => ({ ...f, [k]: e.target.value }))} />
    </div>
  )
  return (
    <form
      className="form"
      style={{ marginTop: 16 }}
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      {field('name', 'new.name')}
      {field('age', 'profile.age', 'number')}
      {field('emergency_contact', 'profile.contact', 'tel')}
      {field('timezone', 'profile.timezone')}
      <span className="hint">{t('profile.timezone.hint')}</span>
      <fieldset className="field plain-fieldset">
        <legend>{t('profile.usual')}</legend>
        <div className="form-grid">
          {(['morning', 'afternoon', 'evening', 'night'] as const).map((p, i) => (
            <div className="field" key={p}>
              <label htmlFor={`u-${p}`}>{t(`today.slot.${p}` as MessageKey)}</label>
              <input id={`u-${p}`} type="time" required className="input" value={usual[i]} onChange={(e) => setUsual((u) => u.map((x, j) => (j === i ? e.target.value : x)))} />
            </div>
          ))}
        </div>
        <span className="hint">{t('profile.usual.hint')}</span>
      </fieldset>
      {save.error && <p className="notice notice--error">{t('profile.saveFailed', { detail: errorText(save.error) })}</p>}
      <div className="form-actions">
        <button type="button" className="btn" onClick={() => setOpen(false)}>
          {t('meds.form.cancel')}
        </button>
        <button className="btn btn--ink" disabled={save.isPending || !form.name.trim()}>
          {t('profile.save')}
        </button>
      </div>
    </form>
  )
}
