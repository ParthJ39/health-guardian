import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { AlertCircle, RefreshCw, X } from 'lucide-react'
import { t } from '../i18n'
import { API_BASE, ApiError } from '../lib/api'

// ---------- avatar ----------

// Person colours: none of them is apricot (attention) or green (done).
const PEOPLE = ['#5B4FC4', '#B0457A', '#2A6F8F', '#8A5A1F', '#3D5A99', '#7A4F9A']

export function personColor(name: string) {
  let h = 0
  for (const c of name.toLowerCase()) h = (h * 31 + c.charCodeAt(0)) >>> 0
  return PEOPLE[h % PEOPLE.length]
}

export function initials(name: string) {
  const parts = name.trim().split(/\s+/)
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || '?'
}

export function Avatar({ name, size }: { name: string; size?: 'sm' | 'lg' }) {
  const cls = `avatar${size ? ` avatar--${size}` : ''}${name ? '' : ' avatar--unknown'}`
  return (
    <span className={cls} style={name ? { background: personColor(name) } : undefined} aria-hidden="true">
      {name ? initials(name) : '?'}
    </span>
  )
}

// ---------- skeleton ----------

export function Skeleton({ h = 20, w = '100%', r }: { h?: number; w?: number | string; r?: number }) {
  return <div className="skeleton" style={{ height: h, width: w, borderRadius: r }} aria-hidden="true" />
}

export function Loading({ lines = 3 }: { lines?: number }) {
  return (
    <div role="status" aria-label={t('state.loading')} style={{ display: 'grid', gap: 12 }}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} h={i === 0 ? 72 : 56} r={20} />
      ))}
    </div>
  )
}

// ---------- errors ----------

export function errorText(e: unknown): string {
  if (e instanceof ApiError && e.status === 0) return t('state.offline', { url: API_BASE })
  if (e instanceof Error) return e.message
  return String(e)
}

export function ErrorNotice({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="notice notice--error" role="alert">
      <AlertCircle size={20} aria-hidden="true" />
      <div style={{ display: 'grid', gap: 8, flex: 1 }}>
        <span>{errorText(error)}</span>
        {onRetry && (
          <span>
            <button className="btn btn--small" onClick={onRetry}>
              <RefreshCw size={16} aria-hidden="true" />
              {t('state.retry')}
            </button>
          </span>
        )}
      </div>
    </div>
  )
}

// ---------- dismissable layers ----------

export function useDismiss(open: boolean, close: () => void, ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    const onDown = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) close()
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onDown)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onDown)
    }
  }, [open, close, ref])
}

function useFocusTrap(ref: React.RefObject<HTMLElement | null>, onClose: () => void) {
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    const el = ref.current
    const first = el?.querySelector<HTMLElement>('[data-autofocus]') ?? el?.querySelector<HTMLElement>('button, input, textarea, select, a[href]')
    first?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
      if (e.key !== 'Tab' || !el) return
      const items = [...el.querySelectorAll<HTMLElement>('button:not(:disabled), input, textarea, select, a[href]')]
      if (!items.length) return
      const [a, z] = [items[0], items[items.length - 1]]
      if (e.shiftKey && document.activeElement === a) {
        e.preventDefault()
        z.focus()
      } else if (!e.shiftKey && document.activeElement === z) {
        e.preventDefault()
        a.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      prev?.focus?.()
    }
  }, [ref, onClose])
}

export function Sheet({
  title,
  onClose,
  children,
  stone,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  stone?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const id = useId()
  useFocusTrap(ref, onClose)
  return createPortal(
    <div className="sheet-backdrop" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} className={`sheet${stone ? ' sheet--stone' : ''}`} role="dialog" aria-modal="true" aria-labelledby={id}>
        <div className="sheet-grip" aria-hidden="true" />
        <div className="sheet-head">
          <h2 className="h2" id={id}>
            {title}
          </h2>
          <button className="btn btn--ghost btn--icon" onClick={onClose} aria-label={t('composer.close')}>
            <X size={22} aria-hidden="true" />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const id = useId()
  useFocusTrap(ref, onClose)
  return createPortal(
    <div className="why" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} className="why-card" role="dialog" aria-modal="true" aria-labelledby={id}>
        <h2 className="h2" id={id}>
          {title}
        </h2>
        {children}
      </div>
    </div>,
    document.body,
  )
}

export function useMediaQuery(q: string) {
  const [match, setMatch] = useState(() => window.matchMedia(q).matches)
  useEffect(() => {
    const m = window.matchMedia(q)
    const on = () => setMatch(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [q])
  return match
}

export const useIsPhone = () => useMediaQuery('(max-width: 899px)')
