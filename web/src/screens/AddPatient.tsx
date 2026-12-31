import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { t } from '../i18n'
import { api } from '../lib/api'
import { useSession } from '../lib/session'
import { errorText } from '../components/ui'

export function AddPatient() {
  const nav = useNavigate()
  const qc = useQueryClient()
  const { setPatientId } = useSession()
  const [name, setName] = useState('')
  const [age, setAge] = useState('')
  const [gender, setGender] = useState('Female')
  const [contact, setContact] = useState('')
  const [circle, setCircle] = useState('')
  const [invalid, setInvalid] = useState(false)

  const create = useMutation({
    mutationFn: () => {
      const people = circle
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
      return api.createPatient({
        id: `P${Date.now().toString(36).toUpperCase()}`,
        name: name.trim(),
        age: Number(age),
        gender,
        emergency_contact: contact.trim() || undefined,
        care_circle: people,
        conditions: [],
      })
    },
    onSuccess: async (p) => {
      await qc.invalidateQueries({ queryKey: ['patients'] })
      setPatientId(p.id)
      const me = p.care_circle?.[0]
      if (me) localStorage.setItem(`hg.as.${p.id}`, me)
      nav('/medicines')
    },
  })

  const ageN = Number(age)
  const valid = name.trim() && age !== '' && ageN >= 0 && ageN <= 120

  return (
    <div style={{ maxWidth: 640 }}>
      <header className="page-head">
        <h1 className="h1">{t('new.title')}</h1>
        <p className="lead">{t('new.sub')}</p>
      </header>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          if (!valid) {
            setInvalid(true)
            return
          }
          create.mutate()
        }}
        noValidate
      >
        <div className="field">
          <label htmlFor="n-name">{t('new.name')}</label>
          <input id="n-name" className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" aria-invalid={invalid && !name.trim()} />
        </div>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="n-age">{t('new.age')}</label>
            <input id="n-age" className="input" inputMode="numeric" value={age} onChange={(e) => setAge(e.target.value.replace(/\D/g, ''))} aria-invalid={invalid && !(ageN >= 0 && ageN <= 120 && age !== '')} />
          </div>
          <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
            <legend style={{ fontWeight: 640, marginBottom: 6 }}>{t('new.gender')}</legend>
            <div className="segmented">
              {(['Female', 'Male', 'Other'] as const).map((g) => (
                <button type="button" key={g} aria-pressed={gender === g} onClick={() => setGender(g)} style={{ minHeight: 48 }}>
                  {t(`new.gender.${g.toLowerCase()}` as 'new.gender.female')}
                </button>
              ))}
            </div>
          </fieldset>
        </div>
        <div className="field">
          <label htmlFor="n-contact">{t('new.contact')}</label>
          <input id="n-contact" className="input" type="tel" inputMode="tel" value={contact} onChange={(e) => setContact(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="n-circle">{t('new.circle')}</label>
          <input id="n-circle" className="input" value={circle} onChange={(e) => setCircle(e.target.value)} aria-describedby="n-circle-hint" />
          <span className="hint" id="n-circle-hint">
            {t('new.circle.hint')}
          </span>
        </div>
        {invalid && !valid && (
          <p className="notice notice--error" role="alert">
            {t('new.invalid')}
          </p>
        )}
        {create.error && (
          <p className="notice notice--error" role="alert">
            {t('new.failed', { detail: errorText(create.error) })}
          </p>
        )}
        <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
          <button className="btn btn--ink" disabled={create.isPending}>
            {create.isPending ? t('new.saving') : t('new.save')}
          </button>
        </div>
      </form>
    </div>
  )
}
