import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { t } from '../i18n'
import { api } from '../lib/api'
import { firstName, useSession } from '../lib/session'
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
            <p className="meta" style={{ marginTop: 16 }}>
              {t('profile.readonly')}
            </p>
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
          </section>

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
