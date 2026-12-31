import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Info, PencilLine, Plus, Search, X } from 'lucide-react'
import { t, type MessageKey } from '../i18n'
import { api, type ListedMedicine, type Medication, type MedicationInput } from '../lib/api'
import { describeSchedule, slotLabel } from '../lib/care'
import { useMedications, useSession } from '../lib/session'
import { Sheet, errorText } from './ui'

const PARTS = ['morning', 'afternoon', 'evening', 'night'] as const
export const USUAL_TIMES = ['08:00', '14:00', '20:00', '22:00']

export interface Prefill {
  name?: string
  dosage?: string
  doctor?: string
  times?: string[]
}

/** Add a medicine, or edit how one is taken. Name first, then when, then everything optional behind one button. */
export function MedicineForm({ med, prefill, onClose }: { med?: Medication; prefill?: Prefill; onClose: () => void }) {
  const { patient, patientId, loggingAs } = useSession()
  const qc = useQueryClient()
  const meds = useMedications(patientId)
  const usual = patient?.usual_times?.length === 4 ? patient.usual_times : USUAL_TIMES

  // An edit starts from the newest version, including a change still waiting for a yes.
  const start = useMemo<Medication | undefined>(() => (med ? { ...med, ...(med.pending ? JSON.parse(med.pending) : {}) } : undefined), [med])
  const [picked, setPicked] = useState<{ name: string; ingredient?: string; code?: string } | null>(
    start ? { name: start.brand || start.name, ingredient: start.ingredient, code: start.list_code } : null,
  )
  const [changingBrand, setChangingBrand] = useState(false)
  const [dosage, setDosage] = useState(start?.dosage ?? prefill?.dosage ?? '')
  const [times, setTimes] = useState<string[]>(start?.time_schedule ?? prefill?.times ?? [])
  const [custom, setCustom] = useState('')
  const [repeat, setRepeat] = useState<'daily' | 'weekdays' | 'as_needed'>(start?.repeat ?? 'daily')
  const [weekdays, setWeekdays] = useState<number[]>(start?.weekdays ?? [])
  const [endDate, setEndDate] = useState((start?.end_date ?? '').slice(0, 10))
  const [food, setFood] = useState<string>(start?.food ?? '')
  const [doctor, setDoctor] = useState(start?.prescribing_doctor ?? prefill?.doctor ?? '')
  const [purpose, setPurpose] = useState(start?.purpose ?? '')
  const [more, setMore] = useState(!!start && (start.repeat !== undefined && start.repeat !== 'daily' || !!start.end_date || !!start.food))
  const [problem, setProblem] = useState('')

  const doctors = [...new Set((meds.data ?? []).map((m) => m.prescribing_doctor).filter(Boolean))] as string[]
  const schedule = { time_schedule: [...times].sort(), repeat, weekdays, end_date: endDate, food }

  const save = useMutation({
    mutationFn: () => {
      const body: MedicationInput = {
        dosage: dosage.trim(),
        purpose: purpose.trim(),
        prescribing_doctor: doctor.trim(),
        ingredient: picked?.ingredient ?? '',
        list_code: picked?.code ?? '',
        strength: dosage.trim(),
        logged_by: loggingAs,
        ...schedule,
        weekdays: repeat === 'weekdays' ? weekdays : [],
        food: food as MedicationInput['food'],
      }
      if (med) return api.updateMedication(patientId!, med.name, { ...body, brand: picked!.name })
      return api.addMedication(patientId!, { ...body, name: picked!.name })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['meds', patientId] })
      void qc.invalidateQueries({ queryKey: ['doses', patientId] })
      onClose()
    },
  })

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!picked) return setProblem(t('meds.form.required'))
    if (repeat !== 'as_needed' && times.length === 0) return setProblem(t('meds.form.timesRequired'))
    if (repeat === 'weekdays' && weekdays.length === 0) return setProblem(t('meds.form.daysRequired'))
    setProblem('')
    save.mutate()
  }

  const toggle = (time: string) => setTimes((x) => (x.includes(time) ? x.filter((y) => y !== time) : [...x, time].sort()))
  const extra = times.filter((x) => !usual.includes(x))

  return (
    <Sheet title={med ? t('meds.edit.title', { med: med.label ?? med.name }) : t('meds.form.title')} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {picked && !changingBrand ? (
          <div className="picked">
            <div>
              <b>{picked.name}</b>
              <p className="meta">{picked.code ? picked.ingredient : t('meds.form.notMatched')}</p>
            </div>
            <button type="button" className="btn btn--small" onClick={() => (med ? setChangingBrand(true) : setPicked(null))}>
              {t(med ? 'meds.form.changeBrand' : 'meds.form.change')}
            </button>
          </div>
        ) : (
          <MedicineSearch
            initial={med ? '' : prefill?.name}
            hint={t(med ? 'meds.form.brandHint' : 'meds.form.searchHint')}
            onPick={(m) => {
              setPicked({ name: m.name, ingredient: m.ingredient, code: m.code })
              if (m.strength) setDosage(m.strength)
              setChangingBrand(false)
              setProblem('')
            }}
          />
        )}

        {picked && !changingBrand && (
          <>
            <div className="field">
              <label htmlFor="m-dose">{t('meds.form.dosage')}</label>
              <input id="m-dose" className="input" value={dosage} onChange={(e) => setDosage(e.target.value)} placeholder={t('meds.form.dosage.hint')} />
              <span className="hint">{t('meds.form.dosage.check')}</span>
            </div>

            {repeat !== 'as_needed' && (
              <fieldset className="field plain-fieldset">
                <legend>{t('meds.form.when')}</legend>
                <div className="parts">
                  {PARTS.map((p, i) => (
                    <button key={p} type="button" className="part" aria-pressed={times.includes(usual[i])} onClick={() => toggle(usual[i])}>
                      <span className="part-mark">{times.includes(usual[i]) && <Check size={16} strokeWidth={3} aria-hidden="true" />}</span>
                      <b>{t(`today.slot.${p}` as MessageKey)}</b>
                      <small>{usual[i]}</small>
                    </button>
                  ))}
                </div>
                <div className="times-edit">
                  {extra.map((x) => (
                    <span className="time-tag" key={x}>
                      {x} <small>{slotLabel(x)}</small>
                      <button type="button" onClick={() => toggle(x)} aria-label={t('meds.form.removeTime', { time: x })}>
                        <X size={16} aria-hidden="true" />
                      </button>
                    </span>
                  ))}
                  <input type="time" className="input" style={{ width: 130 }} value={custom} onChange={(e) => setCustom(e.target.value)} aria-label={t('meds.form.otherTime')} />
                  <button
                    type="button"
                    className="btn"
                    disabled={!custom || times.includes(custom)}
                    onClick={() => {
                      toggle(custom)
                      setCustom('')
                    }}
                  >
                    <Plus size={18} aria-hidden="true" />
                    {t('meds.form.otherTime')}
                  </button>
                </div>
              </fieldset>
            )}

            {!more ? (
              <button type="button" className="btn btn--ghost" onClick={() => setMore(true)} aria-expanded={false}>
                <PencilLine size={18} aria-hidden="true" />
                {t('meds.form.more')}
              </button>
            ) : (
              <div className="more-options">
                <fieldset className="field plain-fieldset">
                  <legend>{t('meds.form.repeat')}</legend>
                  <div className="segmented">
                    {(['daily', 'weekdays', 'as_needed'] as const).map((r) => (
                      <button key={r} type="button" aria-pressed={repeat === r} onClick={() => setRepeat(r)}>
                        {t(`meds.repeat.${r}` as MessageKey)}
                      </button>
                    ))}
                  </div>
                  {repeat === 'weekdays' && (
                    <div className="days">
                      {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                        <button
                          key={d}
                          type="button"
                          className="day"
                          aria-pressed={weekdays.includes(d)}
                          onClick={() => setWeekdays((x) => (x.includes(d) ? x.filter((y) => y !== d) : [...x, d].sort()))}
                        >
                          {t(`day.${d}` as MessageKey)}
                        </button>
                      ))}
                    </div>
                  )}
                </fieldset>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="m-end">{t('meds.form.until')}</label>
                    <input id="m-end" type="date" className="input" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="m-food">{t('meds.form.food')}</label>
                    <select id="m-food" className="input" value={food} onChange={(e) => setFood(e.target.value)}>
                      {(['', 'before', 'after', 'with'] as const).map((f) => (
                        <option key={f} value={f}>
                          {t(`meds.food.${f || 'any'}` as MessageKey)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="m-doc">{t('meds.form.doctor')}</label>
                    <input id="m-doc" className="input" list="m-doctors" value={doctor} onChange={(e) => setDoctor(e.target.value)} />
                    <datalist id="m-doctors">
                      {doctors.map((d) => (
                        <option key={d} value={d} />
                      ))}
                    </datalist>
                  </div>
                  <div className="field">
                    <label htmlFor="m-purpose">{t('meds.form.purpose')}</label>
                    <input id="m-purpose" className="input" value={purpose} onChange={(e) => setPurpose(e.target.value)} />
                  </div>
                </div>
              </div>
            )}

            {(times.length > 0 || repeat === 'as_needed') && (
              <p className="notice notice--care readback" role="status">
                <Check size={18} aria-hidden="true" />
                <span>
                  <b>{[picked.name, dosage].filter(Boolean).join(' ')}</b>, {describeSchedule(schedule)}. {t('meds.form.readback')}
                </span>
              </p>
            )}
          </>
        )}

        <p className="notice">
          <Info size={18} aria-hidden="true" />
          {t('meds.form.note')}
        </p>
        {(problem || save.error) && (
          <p className="notice notice--error" role="alert">
            {problem || t('meds.form.failed', { detail: errorText(save.error) })}
          </p>
        )}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>
            {t('meds.form.cancel')}
          </button>
          <button className="btn btn--ink" disabled={save.isPending || !picked || changingBrand}>
            {save.isPending ? t('meds.form.saving') : t('meds.form.save')}
          </button>
        </div>
      </form>
    </Sheet>
  )
}

/** Type a few letters, then choose. Nothing is ever chosen automatically. */
export function MedicineSearch({
  initial = '',
  hint,
  onPick,
}: {
  initial?: string
  hint: string
  onPick: (m: { name: string; ingredient?: string; strength?: string; code?: string }) => void
}) {
  const [text, setText] = useState(initial)
  const [query, setQuery] = useState(initial)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const id = setTimeout(() => setQuery(text.trim()), 200)
    return () => clearTimeout(id)
  }, [text])
  const found = useQuery({
    queryKey: ['medicine-list', query],
    queryFn: () => api.searchMedicines(query),
    enabled: query.length >= 2,
    placeholderData: (prev) => prev,
    staleTime: 60 * 60_000,
  })
  const results: ListedMedicine[] = text.trim().length >= 2 ? (found.data?.results ?? []) : []
  const typed = text.trim().replace(/\s+/g, ' ')

  return (
    <div className="field">
      <label htmlFor="m-search">{t('meds.form.name')}</label>
      <div className="search-box">
        <Search size={20} aria-hidden="true" />
        <input
          id="m-search"
          ref={input}
          className="input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()}
          autoComplete="off"
          placeholder={t('meds.form.search')}
          aria-describedby="m-search-hint"
          data-autofocus
        />
      </div>
      <span className="hint" id="m-search-hint">
        {found.data && !found.data.available ? t('meds.form.noList') : hint}
      </span>
      {typed.length >= 2 && (
        <ul className="results" aria-label={t('meds.form.results')}>
          {results.map((r) => (
            <li key={r.code}>
              <button type="button" onClick={() => onPick({ name: r.brand, ingredient: r.ingredient, strength: r.strength, code: r.code })}>
                <span>
                  <b>{r.brand}</b> {r.strength}
                </span>
                <small>
                  {r.ingredient} · {r.form}
                </small>
              </button>
            </li>
          ))}
          <li>
            <button type="button" className="as-written" onClick={() => onPick({ name: typed })}>
              <span>
                <Plus size={16} aria-hidden="true" /> {t('meds.form.asWritten', { name: typed })}
              </span>
            </button>
          </li>
        </ul>
      )}
    </div>
  )
}
