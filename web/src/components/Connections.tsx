import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Copy, Send } from 'lucide-react'
import { t, type MessageKey } from '../i18n'
import { api, type ContactPerson } from '../lib/api'
import { firstName, useContacts, useSession } from '../lib/session'
import { ErrorNotice, Skeleton, errorText } from './ui'

/** Who is connected on Telegram, and which one person gets the reminders. */
export function Connections() {
  const { patient, patientId } = useSession()
  const contacts = useContacts(patientId)
  const qc = useQueryClient()
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['contacts', patientId] })
    void qc.invalidateQueries({ queryKey: ['meds', patientId] })
  }
  const choose = useMutation({ mutationFn: (name: string) => api.setRemindersTo(patientId!, name), onSuccess: refresh })
  const name = firstName(patient)
  const data = contacts.data

  return (
    <section className="panel" aria-labelledby="ptg" style={{ gridColumn: '1 / -1' }}>
      <h2 className="h2" id="ptg" style={{ marginBottom: 6 }}>
        {t('connect.title')}
      </h2>
      <p className="muted" style={{ marginBottom: 12, maxWidth: 640 }}>
        {t('connect.hint', { name })}
      </p>
      {contacts.error && <ErrorNotice error={contacts.error} onRetry={() => void contacts.refetch()} />}
      {contacts.isLoading && <Skeleton h={56} />}
      {data && !data.enabled && <p className="notice">{t('connect.off')}</p>}
      {data && (
        <div style={{ maxWidth: 640 }}>
          <div className="field" style={{ marginBottom: 12 }}>
            <label htmlFor="reminders-to">{t('connect.to')}</label>
            <select id="reminders-to" className="input" value={data.reminders_to} disabled={choose.isPending} onChange={(e) => choose.mutate(e.target.value)}>
              {data.people.map((p) => (
                <option key={p.name}>{p.name}</option>
              ))}
            </select>
            <span className="hint">{t('connect.to.hint')}</span>
          </div>
          {choose.error && <p className="notice notice--error">{t('profile.saveFailed', { detail: errorText(choose.error) })}</p>}
          <ul className="list">
            {data.people.map((p) => (
              <Person key={p.name} person={p} enabled={data.enabled} onChange={refresh} />
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function Person({ person, enabled, onChange }: { person: ContactPerson; enabled: boolean; onChange: () => void }) {
  const { patientId } = useSession()
  const [copied, setCopied] = useState(false)
  const link = useMutation({ mutationFn: () => api.contactLink(patientId!, person.name), onSuccess: onChange })
  const disconnect = useMutation({ mutationFn: () => api.disconnectContact(patientId!, person.name), onSuccess: onChange })
  const active = person.state === 'active'
  const error = link.error || disconnect.error
  return (
    <li className="connection">
      <div className="connection-row">
        <span>
          <b>{person.name}</b>
          <span className="muted">
            {' · '}
            {t(`connect.state.${person.state}` as MessageKey)}
            {active && !person.is_patient && ` · ${person.off ? t('connect.muted') : t(`connect.updates.${person.updates}` as MessageKey)}`}
          </span>
        </span>
        {active ? (
          <button className="btn btn--small" disabled={disconnect.isPending} onClick={() => disconnect.mutate()}>
            {t('connect.disconnect')}
          </button>
        ) : (
          <button className="btn btn--small" disabled={!enabled || link.isPending} onClick={() => link.mutate()}>
            <Send size={16} aria-hidden="true" />
            {t('connect.link')}
          </button>
        )}
      </div>
      {link.data && !active && (
        <div className="notice connection-link">
          <span>
            {t('connect.link.ready', { name: person.name })}
            <br />
            <a href={link.data.link} target="_blank" rel="noreferrer">
              {link.data.link}
            </a>
          </span>
          <button
            className="btn btn--small"
            onClick={() => {
              void navigator.clipboard.writeText(link.data.link).then(() => setCopied(true))
            }}
          >
            <Copy size={16} aria-hidden="true" />
            {copied ? t('connect.copied') : t('connect.copy')}
          </button>
        </div>
      )}
      {error && <p className="notice notice--error">{errorText(error)}</p>}
    </li>
  )
}
