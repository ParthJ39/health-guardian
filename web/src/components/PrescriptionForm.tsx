import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Camera, Check, CircleAlert, PencilLine, Plus, Trash2 } from 'lucide-react'
import { t } from '../i18n'
import { api, type PrescriptionLine } from '../lib/api'
import { firstName, useMedications, useSession } from '../lib/session'
import { isoDate, patientNow } from '../lib/time'
import { MedicineForm, MedicineSearch, type Prefill } from './MedicineForm'
import { Sheet, errorText } from './ui'

interface Line extends PrescriptionLine {
  key: number
  unclear: boolean
}

let nextKey = 0
const newLine = (more: Partial<Line> = {}): Line => ({
  key: nextKey++, name: '', written: '', dosage: '', timing: '', ingredient: '', list_code: '', confirmed: false, unclear: false, ...more,
})

/** Add a prescription. A photo only makes a draft: each line is checked by a person, one by one, before anything is saved. */
export function PrescriptionForm({ onClose }: { onClose: () => void }) {
  const { patient, patientId, loggingAs } = useSession()
  const meds = useMedications(patientId)
  const qc = useQueryClient()
  const [photo, setPhoto] = useState<File>()
  const [doctor, setDoctor] = useState('')
  const [date, setDate] = useState('')
  const [lines, setLines] = useState<Line[]>()
  const [active, setActive] = useState<number>()
  const [adding, setAdding] = useState<Prefill>()
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : ''), [photo])
  useEffect(() => () => URL.revokeObjectURL(preview), [preview])

  const start = (found: Line[]) => {
    setLines(found)
    setActive(found.find((l) => !l.confirmed)?.key)
  }
  const read = useMutation({
    mutationFn: (file: File) => api.draftPrescription(file),
    onSuccess: (d) => {
      setDoctor(d.doctor)
      setDate(d.date)
      start(d.medicines.length ? d.medicines.map((m) => newLine({ written: m.name, dosage: m.strength, timing: m.timing, unclear: m.unclear })) : [newLine()])
    },
  })
  const save = useMutation({
    mutationFn: () =>
      api.savePrescription(
        patientId!,
        {
          doctor,
          date,
          logged_by: loggingAs,
          medicines: lines!.map(({ name, written, dosage, timing, ingredient, list_code, confirmed }) => ({ name, written, dosage, timing, ingredient, list_code, confirmed })),
        },
        photo,
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['prescriptions', patientId] })
      void qc.invalidateQueries({ queryKey: ['doctor-questions', patientId] })
    },
  })

  if (adding) return <MedicineForm prefill={adding} onClose={() => setAdding(undefined)} />

  const change = (key: number, more: Partial<Line>) => setLines((x) => x!.map((l) => (l.key === key ? { ...l, confirmed: false, ...more } : l)))
  const confirm = (key: number) => {
    const after = lines!.map((l) => (l.key === key ? { ...l, confirmed: true } : l))
    setLines(after)
    setActive(after.find((l) => !l.confirmed)?.key)
  }
  const left = lines?.filter((l) => !l.confirmed).length ?? 0

  if (save.isSuccess) {
    const same = (l: Line) =>
      (meds.data ?? []).some((m) => [m.name, m.brand].some((n) => n?.toLowerCase() === l.name.toLowerCase()) || (!!l.ingredient && l.ingredient === m.ingredient))
    return (
      <Sheet title={t('rx.saved.title')} onClose={onClose}>
        <p>{t('rx.saved.hint', { name: firstName(patient) })}</p>
        <ul className="list">
          {lines!.map((l) => (
            <li key={l.key}>
              <span>
                <b>{l.name}</b> <span className="muted">{[l.dosage, l.timing].filter(Boolean).join(' · ')}</span>
              </span>
              {same(l) ? (
                <span className="meta">{t('rx.saved.onList')}</span>
              ) : (
                <button className="btn btn--small" onClick={() => setAdding({ name: l.name, dosage: l.dosage, doctor })}>
                  <Plus size={16} aria-hidden="true" />
                  {t('rx.saved.add')}
                </button>
              )}
            </li>
          ))}
        </ul>
        <div className="form-actions">
          <button className="btn btn--ink" onClick={onClose}>
            {t('rx.saved.done')}
          </button>
        </div>
      </Sheet>
    )
  }

  if (!lines)
    return (
      <Sheet title={t('rx.add')} onClose={onClose}>
        <p className="muted">{t('rx.start')}</p>
        <div className="rx-start">
          <label className={`btn btn--ink${read.isPending ? ' is-busy' : ''}`}>
            <Camera size={20} aria-hidden="true" />
            {read.isPending ? t('rx.reading') : t('rx.photo')}
            <input
              type="file"
              className="sr-only"
              accept="image/jpeg,image/png,image/webp"
              disabled={read.isPending}
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (!file) return
                setPhoto(file)
                read.mutate(file)
              }}
            />
          </label>
          <button className="btn" disabled={read.isPending} onClick={() => start([newLine()])}>
            <PencilLine size={20} aria-hidden="true" />
            {photo ? t('rx.typeWithPhoto') : t('rx.type')}
          </button>
        </div>
        <p className="meta">{t('rx.privacy')}</p>
        {read.error && (
          <p className="notice notice--error" role="alert">
            {errorText(read.error)}
          </p>
        )}
      </Sheet>
    )

  return (
    <Sheet title={t('rx.check')} onClose={onClose}>
      {preview && (
        <a href={preview} target="_blank" rel="noreferrer" className="rx-photo">
          <img src={preview} alt={t('rx.photo.alt')} />
          <span className="meta">{t('rx.photo.open')}</span>
        </a>
      )}
      {photo && !read.error && (
        <p className="notice">
          <CircleAlert size={18} aria-hidden="true" />
          {t('rx.check.hint')}
        </p>
      )}
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate()
        }}
      >
        <div className="form-grid">
          <div className="field">
            <label htmlFor="rx-doctor">{t('rx.doctor')}</label>
            <input id="rx-doctor" className="input" required value={doctor} onChange={(e) => setDoctor(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="rx-date">{t('rx.date')}</label>
            <input id="rx-date" type="date" className="input" required max={isoDate(patientNow())} value={date} onChange={(e) => setDate(e.target.value)} />
          </div>
        </div>
        <ol className="rx-lines">
          {lines.map((l) => (
            <li key={l.key} className={`rx-line${l.confirmed ? ' rx-line--ok' : ''}`}>
              {active !== l.key ? (
                <button type="button" className="rx-line-closed" onClick={() => setActive(l.key)}>
                  <span>
                    <b>{l.name || l.written || t('rx.line.empty')}</b> <span className="muted">{[l.dosage, l.timing].filter(Boolean).join(' · ')}</span>
                  </span>
                  <span className="meta">
                    {l.confirmed ? (
                      <>
                        <Check size={16} aria-hidden="true" /> {t('rx.line.checked')}
                      </>
                    ) : (
                      t('rx.line.toCheck')
                    )}
                  </span>
                </button>
              ) : (
                <div className="rx-line-open">
                  {l.written && (
                    <p className="meta">
                      {t('rx.line.written', { name: l.written })} {l.unclear && <b>{t('rx.line.unclear')}</b>}
                    </p>
                  )}
                  {l.name ? (
                    <div className="picked">
                      <div>
                        <b>{l.name}</b>
                        <p className="meta">{l.ingredient || t('meds.form.notMatched')}</p>
                      </div>
                      <button type="button" className="btn btn--small" onClick={() => change(l.key, { name: '', ingredient: '', list_code: '' })}>
                        {t('meds.form.change')}
                      </button>
                    </div>
                  ) : (
                    <MedicineSearch
                      initial={l.written}
                      hint={t('rx.line.search')}
                      onPick={(m) =>
                        // The strength on the paper is kept; the list's is used only when the paper gave none.
                        change(l.key, { name: m.name, ingredient: m.ingredient ?? '', list_code: m.code ?? '', dosage: l.dosage || m.strength || '' })
                      }
                    />
                  )}
                  <div className="form-grid">
                    <div className="field">
                      <label htmlFor={`rx-d-${l.key}`}>{t('meds.form.dosage')}</label>
                      <input id={`rx-d-${l.key}`} className="input" value={l.dosage} onChange={(e) => change(l.key, { dosage: e.target.value })} placeholder={t('meds.form.dosage.hint')} />
                    </div>
                    <div className="field">
                      <label htmlFor={`rx-t-${l.key}`}>{t('rx.line.timing')}</label>
                      <input id={`rx-t-${l.key}`} className="input" value={l.timing} onChange={(e) => change(l.key, { timing: e.target.value })} placeholder="1-0-1" />
                    </div>
                  </div>
                  <div className="form-actions">
                    <button
                      type="button"
                      className="btn"
                      onClick={() => {
                        const rest = lines.filter((x) => x.key !== l.key)
                        setLines(rest)
                        setActive(rest.find((x) => !x.confirmed)?.key)
                      }}
                    >
                      <Trash2 size={18} aria-hidden="true" />
                      {t('rx.line.remove')}
                    </button>
                    <button type="button" className="btn btn--ink" disabled={!l.name} onClick={() => confirm(l.key)}>
                      <Check size={18} aria-hidden="true" />
                      {t('rx.line.confirm')}
                    </button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ol>
        <button
          type="button"
          className="btn btn--ghost"
          onClick={() => {
            const l = newLine()
            setLines([...lines, l])
            setActive(l.key)
          }}
        >
          <Plus size={18} aria-hidden="true" />
          {t('rx.line.add')}
        </button>
        {save.error && (
          <p className="notice notice--error" role="alert">
            {t('profile.saveFailed', { detail: errorText(save.error) })}
          </p>
        )}
        <div className="form-actions">
          <span className="meta">{left > 0 && t('rx.left', { count: left })}</span>
          <button className="btn btn--ink" disabled={save.isPending || left > 0 || !lines.length}>
            {t('rx.save')}
          </button>
        </div>
      </form>
    </Sheet>
  )
}
