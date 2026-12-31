import { useMemo, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Download, Sparkles } from 'lucide-react'
import { t } from '../i18n'
import { api } from '../lib/api'
import { capitalise } from '../lib/care'
import { firstName, useMedications, useSession } from '../lib/session'
import { addDays, isoDate, parseStamp, patientNow, whenLabel } from '../lib/time'
import { RichText } from '../components/RichText'
import { ErrorNotice, Skeleton, errorText } from '../components/ui'

const RANGES = [7, 14, 30, 90]

export function Report() {
  const { patient, patientId } = useSession()
  const meds = useMedications(patientId)
  const [days, setDays] = useState(14)
  const name = firstName(patient)

  // The backend treats end_date as midnight (known bug 13), so ask for tomorrow
  // to include today's entries.
  const range = () => ({ start: isoDate(addDays(patientNow(), -days)), end: isoDate(patientNow()) })

  const report = useMutation({
    mutationKey: ['report', patientId, days],
    mutationFn: () => {
      const r = range()
      return api.report(patientId!, r.start, r.end)
    },
  })
  const pdf = useMutation({
    mutationFn: async () => {
      const r = range()
      const blob = await api.reportPdf(patientId!, r.start, r.end)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${name || 'patient'}-health-report-${isoDate(patientNow())}.pdf`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 2000)
    },
  })

  const symptoms = useMemo(() => {
    const map = new Map<string, { name: string; count: number; last: Date; worst: string }>()
    const rank = ['mild', 'moderate', 'severe', 'critical']
    for (const s of report.data?.symptoms ?? []) {
      const key = s.name.toLowerCase()
      const at = parseStamp(s.timestamp)
      const cur = map.get(key)
      if (!cur) map.set(key, { name: s.name, count: 1, last: at, worst: s.severity ?? '' })
      else {
        cur.count++
        if (at > cur.last) cur.last = at
        if (rank.indexOf(s.severity ?? '') > rank.indexOf(cur.worst)) cur.worst = s.severity ?? ''
      }
    }
    return [...map.values()].sort((a, b) => b.count - a.count)
  }, [report.data])

  return (
    <>
      <header className="page-head">
        <h1 className="h1">{t('report.title')}</h1>
        <p className="lead">{t('report.sub', { name, days })}</p>
      </header>

      <div className="toolbar" style={{ marginBottom: 28 }}>
        <div className="segmented" role="group" aria-label={t('report.range')}>
          {RANGES.map((r) => (
            <button
              key={r}
              aria-pressed={days === r}
              onClick={() => {
                setDays(r)
                report.reset()
              }}
            >
              {t('history.days', { count: r })}
            </button>
          ))}
        </div>
        <button className="btn btn--ink" onClick={() => report.mutate()} disabled={report.isPending || !patientId}>
          <Sparkles size={18} aria-hidden="true" />
          {report.isPending ? t('report.preparing', { days }) : t('report.prepare')}
        </button>
        <button className="btn" onClick={() => pdf.mutate()} disabled={pdf.isPending || !patientId}>
          <Download size={18} aria-hidden="true" />
          {pdf.isPending ? t('report.pdf.working') : t('report.pdf')}
        </button>
      </div>
      {pdf.error && <p className="notice notice--error" style={{ marginBottom: 16 }}>{t('report.pdf.failed')}</p>}

      {report.error ? (
        <ErrorNotice error={new Error(t('report.failed', { detail: errorText(report.error) }))} onRetry={() => report.mutate()} />
      ) : report.isPending ? (
        <div className="report">
          <div style={{ display: 'grid', gap: 12 }}>
            <Skeleton h={28} w="40%" />
            <Skeleton h={20} />
            <Skeleton h={20} />
            <Skeleton h={20} w="80%" />
          </div>
          <Skeleton h={240} r={20} />
        </div>
      ) : !report.data ? (
        <div className="empty">
          <span>{t('report.empty')}</span>
          <span className="meta">{t('report.privacy')}</span>
        </div>
      ) : (
        <div className="report">
          <section aria-labelledby="sum-title" style={{ display: 'grid', gap: 12 }}>
            <h2 className="h2" id="sum-title">
              {t('report.summary')}
            </h2>
            <RichText className="report-summary" text={report.data.ai_summary} />
            <p className="meta">{t('report.summary.note')}</p>
          </section>
          <aside style={{ display: 'grid', gap: 24 }}>
            <section className="panel" aria-labelledby="sym-title">
              <h2 className="h2" id="sym-title" style={{ marginBottom: 8 }}>
                {t('report.symptoms')}
              </h2>
              {symptoms.length === 0 ? (
                <p className="muted">{t('report.symptoms.none')}</p>
              ) : (
                <div className="sym-list">
                  {symptoms.map((s) => (
                    <div className="sym" key={s.name}>
                      <div>
                        <b>{capitalise(s.name)}</b>
                        <p className="meta">
                          {s.worst && `${s.worst} · `}
                          {t('report.lastSeen', { when: whenLabel(s.last) })}
                        </p>
                      </div>
                      <span className="sym-count">{t('report.times', { count: s.count })}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
            <section className="panel" aria-labelledby="rm-title">
              <h2 className="h2" id="rm-title" style={{ marginBottom: 8 }}>
                {t('report.meds')}
              </h2>
              <ul className="list">
                {(meds.data ?? []).map((m) => (
                  <li key={m.name}>
                    <b>{m.name}</b>
                    <span className="muted">
                      {[m.dosage, m.time_schedule?.join(', ')].filter(Boolean).join(' · ')}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </aside>
        </div>
      )}
    </>
  )
}
