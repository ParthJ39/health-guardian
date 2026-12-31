import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, EyeOff, Image, Plus, Undo2, X } from 'lucide-react'
import { fmt, t } from '../i18n'
import { api, type DoctorQuestion, type Prescription } from '../lib/api'
import { capitalise } from '../lib/care'
import { firstName, useSession } from '../lib/session'
import { PrescriptionForm } from '../components/PrescriptionForm'
import { Dialog, ErrorNotice, Loading, errorText } from '../components/ui'

const writtenDate = (day: string) => fmt.date(new Date(`${day}T12:00:00`))

/** What to ask at the next visit, each with the facts behind it, and the prescriptions those facts come from. */
export function Doctor() {
  const { patient, patientId } = useSession()
  const name = firstName(patient)
  const data = useQuery({ queryKey: ['doctor-questions', patientId], queryFn: () => api.doctorQuestions(patientId!), enabled: !!patientId })
  const rx = useQuery({ queryKey: ['prescriptions', patientId], queryFn: () => api.prescriptions(patientId!), enabled: !!patientId })
  const [adding, setAdding] = useState(false)
  const [showDone, setShowDone] = useState(false)
  const open = data.data?.questions.filter((q) => q.state === 'open') ?? []
  const done = data.data?.questions.filter((q) => q.state !== 'open') ?? []

  return (
    <>
      <header className="page-head page-head--row">
        <div style={{ display: 'grid', gap: 8 }}>
          <h1 className="h1">{t('doctor.title')}</h1>
          <p className="lead">{t('doctor.sub', { name })}</p>
        </div>
        <button className="btn btn--ink" onClick={() => setAdding(true)}>
          <Plus size={20} aria-hidden="true" />
          {t('rx.add')}
        </button>
      </header>

      {data.error ? (
        <ErrorNotice error={data.error} onRetry={() => void data.refetch()} />
      ) : !data.data ? (
        <Loading lines={3} />
      ) : (
        <>
          <section aria-labelledby="dq">
            <h2 className="h2" id="dq" style={{ marginBottom: 12 }}>
              {t('doctor.questions')}
            </h2>
            {data.data.prescriptions === 0 && <p className="notice" style={{ marginBottom: 12 }}>{t('doctor.noRx')}</p>}
            {open.length ? (
              <ul className="questions">
                {open.map((q) => (
                  <Question key={q.id} q={q} />
                ))}
              </ul>
            ) : (
              <p className="empty">{data.data.nothing}</p>
            )}
            {done.length > 0 && (
              <button className="btn btn--ghost" aria-expanded={showDone} onClick={() => setShowDone((v) => !v)}>
                {t(showDone ? 'doctor.done.hide' : 'doctor.done.show', { count: done.length })}
              </button>
            )}
            {showDone && (
              <ul className="questions">
                {done.map((q) => (
                  <Question key={q.id} q={q} />
                ))}
              </ul>
            )}
            <p className="meta" style={{ marginTop: 12 }}>
              {t('doctor.note')} {data.data.side_effects_note}
            </p>
          </section>

          <section className="section" aria-labelledby="dr">
            <h2 className="h2" id="dr" style={{ marginBottom: 12 }}>
              {data.data.since ? t('doctor.reported.since', { date: writtenDate(data.data.since) }) : t('doctor.reported')}
            </h2>
            {data.data.reported.length ? (
              <p>{data.data.reported.map((r) => `${capitalise(r.name)} (${r.times})`).join(', ')}</p>
            ) : (
              <p className="muted">{t('report.symptoms.none')}</p>
            )}
          </section>
        </>
      )}

      <section className="section" aria-labelledby="rxs">
        <h2 className="h2" id="rxs" style={{ marginBottom: 12 }}>
          {t('rx.title')}
        </h2>
        {rx.error ? (
          <ErrorNotice error={rx.error} onRetry={() => void rx.refetch()} />
        ) : !rx.data ? (
          <Loading lines={2} />
        ) : rx.data.length === 0 ? (
          <p className="empty">{t('rx.none')}</p>
        ) : (
          <div className="meds">
            {rx.data.map((p) => (
              <PrescriptionCard key={p.id} p={p} patientId={patientId!} />
            ))}
          </div>
        )}
      </section>
      {adding && <PrescriptionForm onClose={() => setAdding(false)} />}
    </>
  )
}

function Question({ q }: { q: DoctorQuestion }) {
  const { patientId, loggingAs } = useSession()
  const qc = useQueryClient()
  const [answering, setAnswering] = useState(false)
  const [note, setNote] = useState('')
  const set = useMutation({
    mutationFn: (x: { state: DoctorQuestion['state']; note?: string }) => api.setDoctorQuestion(patientId!, q.id, x.state, x.note ?? '', loggingAs),
    onSuccess: (data) => {
      setAnswering(false)
      qc.setQueryData(['doctor-questions', patientId], data)
    },
  })
  return (
    <li className="question">
      <h3>{q.title}</h3>
      {q.question && <p>{q.question}</p>}
      <ul className="chain" aria-label={t('doctor.chain')}>
        {q.chain.map((c, i) => (
          <li key={i}>{c}</li>
        ))}
      </ul>
      {q.note && <p className="meta">{t('doctor.answer', { note: q.note })}</p>}
      {answering ? (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault()
            set.mutate({ state: 'answered', note })
          }}
        >
          <label htmlFor={`qa-${q.id}`} className="sr-only">
            {t('doctor.answer.label')}
          </label>
          <input id={`qa-${q.id}`} className="input" autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder={t('doctor.answer.label')} />
          <button className="btn btn--ink" disabled={set.isPending}>
            {t('profile.save')}
          </button>
        </form>
      ) : q.state === 'open' ? (
        <div className="question-actions">
          <button className="btn btn--small" onClick={() => setAnswering(true)}>
            <Check size={16} aria-hidden="true" />
            {t('doctor.answered')}
          </button>
          <button className="btn btn--small btn--ghost" disabled={set.isPending} onClick={() => set.mutate({ state: 'hidden' })}>
            <EyeOff size={16} aria-hidden="true" />
            {t('doctor.hide')}
          </button>
        </div>
      ) : (
        <div className="question-actions">
          <button className="btn btn--small" disabled={set.isPending} onClick={() => set.mutate({ state: 'open' })}>
            <Undo2 size={16} aria-hidden="true" />
            {t('doctor.reopen')}
          </button>
        </div>
      )}
      {set.error && <p className="notice notice--error">{errorText(set.error)}</p>}
    </li>
  )
}

function PrescriptionCard({ p, patientId }: { p: Prescription; patientId: string }) {
  const qc = useQueryClient()
  const [asking, setAsking] = useState(false)
  const remove = useMutation({
    mutationFn: () => api.removePrescription(patientId, p.id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['prescriptions', patientId] })
      void qc.invalidateQueries({ queryKey: ['doctor-questions', patientId] })
    },
  })
  return (
    <article className="med">
      <div className="med-head">
        <h3 className="med-name">{p.doctor}</h3>
        <span className="med-dose">{writtenDate(p.date)}</span>
      </div>
      <ul className="chain">
        {p.medicines.map((m, i) => (
          <li key={i}>
            <b>{m.name}</b> {[m.dosage, m.timing].filter(Boolean).join(', ')}
          </li>
        ))}
      </ul>
      {p.confirmed_by && <p className="meta">{t('rx.by', { name: p.confirmed_by })}</p>}
      <div className="question-actions">
        {p.photo && (
          <a className="btn btn--small" href={api.prescriptionPhoto(patientId, p.id)} target="_blank" rel="noreferrer">
            <Image size={16} aria-hidden="true" />
            {t('rx.seePhoto')}
          </a>
        )}
        <button className="btn btn--small btn--ghost" onClick={() => setAsking(true)}>
          <X size={16} aria-hidden="true" />
          {t('rx.remove')}
        </button>
      </div>
      {asking && (
        <Dialog title={t('rx.remove.confirm', { doctor: p.doctor })} onClose={() => setAsking(false)}>
          <p>{t('rx.remove.hint')}</p>
          {remove.error && <p className="notice notice--error">{errorText(remove.error)}</p>}
          <div className="form-actions">
            <button className="btn" onClick={() => setAsking(false)}>
              {t('meds.form.cancel')}
            </button>
            <button className="btn btn--ink" disabled={remove.isPending} onClick={() => remove.mutate()}>
              {t('rx.remove')}
            </button>
          </div>
        </Dialog>
      )}
    </article>
  )
}
