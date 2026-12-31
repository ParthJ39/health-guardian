import { useCallback, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { Check, ChevronDown, FileText, History, Home, Network, Pill, Plus, Stethoscope, UserRound } from 'lucide-react'
import { t } from '../i18n'
import { firstName, useSession } from '../lib/session'
import { ComposerSheet, useComposer } from './Composer'
import { Avatar, useDismiss } from './ui'

function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="18" height="18" viewBox="0 0 32 32">
        <path d="M16 26s-9-5.5-9-12.1A5 5 0 0 1 16 11a5 5 0 0 1 9 2.9C25 20.5 16 26 16 26z" fill="#FF8A5B" />
      </svg>
    </span>
  )
}

function PatientSwitcher({ align = 'right' }: { align?: 'left' | 'right' }) {
  const { patients, patient, setPatientId } = useSession()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, ref)
  const nav = useNavigate()
  if (!patient) return null
  return (
    <div className="picker" ref={ref}>
      <button className="picker-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={t('switcher.label')}>
        <Avatar name={patient.name} />
        <span>
          {patient.name}
          <small>{t('switcher.age', { age: patient.age })}</small>
        </span>
        <ChevronDown size={18} aria-hidden="true" />
      </button>
      {open && (
        <div className={`menu${align === 'left' ? ' menu-left' : ''}`} role="menu">
          {patients.map((p) => (
            <button
              key={p.id}
              role="menuitemradio"
              aria-checked={p.id === patient.id}
              className="menu-item"
              onClick={() => {
                setPatientId(p.id)
                close()
              }}
            >
              <Avatar name={p.name} />
              <span style={{ flex: 1 }}>
                {p.name}
                <small>{t('switcher.age', { age: p.age })}</small>
              </span>
              {p.id === patient.id && <Check size={18} aria-hidden="true" />}
            </button>
          ))}
          <div className="menu-sep" />
          <Link role="menuitem" className="menu-item" to="/profile" onClick={close}>
            <UserRound size={20} aria-hidden="true" />
            {t('nav.profile', { name: firstName(patient) })}
          </Link>
          <Link role="menuitem" className="menu-item phone-only" to="/graph" onClick={close}>
            <Network size={20} aria-hidden="true" />
            {t('nav.graph')}
          </Link>
          <button
            role="menuitem"
            className="menu-item"
            onClick={() => {
              close()
              nav('/new')
            }}
          >
            <Plus size={20} aria-hidden="true" />
            {t('switcher.add')}
          </button>
        </div>
      )}
    </div>
  )
}

function LoggingAsPicker() {
  const { patient, loggingAs, setLoggingAs } = useSession()
  const [open, setOpen] = useState(false)
  const [other, setOther] = useState('')
  const ref = useRef<HTMLDivElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, ref)
  if (!patient) return null
  const circle = patient.care_circle ?? []
  const names = loggingAs && !circle.includes(loggingAs) ? [...circle, loggingAs] : circle
  return (
    <div className="picker" ref={ref}>
      <button
        className="picker-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        aria-label={loggingAs ? t('loggingAs.change', { name: loggingAs }) : t('loggingAs.nobody')}
      >
        <Avatar name={loggingAs} />
        <span className="picker-label">
          <small>{t('loggingAs.label')}</small>
          {loggingAs || t('loggingAs.nobody')}
        </span>
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head">
            <b>{t('loggingAs.title')}</b>
            <p className="meta">{t('loggingAs.hint')}</p>
          </div>
          {names.map((n) => (
            <button
              key={n}
              role="menuitemradio"
              aria-checked={n === loggingAs}
              className="menu-item"
              onClick={() => {
                setLoggingAs(n)
                close()
              }}
            >
              <Avatar name={n} />
              <span style={{ flex: 1 }}>{n}</span>
              {n === loggingAs && <Check size={18} aria-hidden="true" />}
            </button>
          ))}
          <div className="menu-sep" />
          <form
            style={{ display: 'grid', gap: 8, padding: '4px 6px 6px' }}
            onSubmit={(e) => {
              e.preventDefault()
              if (!other.trim()) return
              setLoggingAs(other.trim())
              setOther('')
              close()
            }}
          >
            <label className="meta" htmlFor="as-other">
              {t('loggingAs.other')}
            </label>
            <div style={{ display: 'flex', gap: 8 }}>
              <input id="as-other" className="input" value={other} onChange={(e) => setOther(e.target.value)} placeholder={t('loggingAs.otherPlaceholder')} />
              <button className="btn btn--ink" disabled={!other.trim()}>
                {t('loggingAs.save')}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}

const NAV = [
  { to: '/', key: 'nav.today', icon: Home },
  { to: '/history', key: 'nav.history', icon: History },
  { to: '/medicines', key: 'nav.medicines', icon: Pill },
  { to: '/report', key: 'nav.report', icon: FileText },
  { to: '/doctor', key: 'nav.doctor', icon: Stethoscope },
  { to: '/graph', key: 'nav.graph', icon: Network },
] as const

export function Shell({ children }: { children: ReactNode }) {
  const { open } = useComposer()
  const tab = (i: number) => {
    const n = NAV[i]
    const Icon = n.icon
    return (
      <NavLink to={n.to} end={n.to === '/'}>
        <Icon size={24} aria-hidden="true" />
        <span>{t(n.key)}</span>
      </NavLink>
    )
  }
  return (
    <div className="shell">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <Link to="/" className="brand">
          <BrandMark />
          <span className="brand-text">{t('app.name')}</span>
        </Link>
        <nav className="topnav" aria-label={t('nav.main')}>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === '/'}>
              {t(n.key)}
            </NavLink>
          ))}
        </nav>
        <div className="top-actions">
          <PatientSwitcher />
          <LoggingAsPicker />
        </div>
      </header>

      <header className="phonebar">
        <PatientSwitcher align="left" />
        <LoggingAsPicker />
      </header>

      <main id="main" className="main">
        {children}
      </main>

      <nav className="tabs" aria-label={t('nav.main')}>
        {tab(0)}
        {tab(1)}
        <button className="log" onClick={open}>
          <span>
            <Plus size={28} aria-hidden="true" />
          </span>
          <span>{t('nav.log')}</span>
        </button>
        {tab(2)}
        {tab(3)}
      </nav>
      <ComposerSheet />
    </div>
  )
}
