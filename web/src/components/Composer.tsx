import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, PhoneCall, SendHorizontal } from 'lucide-react'
import { t } from '../i18n'
import { useChat, type ChatTurn } from '../lib/chat'
import { firstName, useSession } from '../lib/session'
import { Avatar, Sheet } from './ui'
import { RichText } from './RichText'

type Chat = ReturnType<typeof useChat> & { open: () => void; close: () => void; isOpen: boolean }
const ChatCtx = createContext<Chat | null>(null)

export function ChatProvider({ children }: { children: ReactNode }) {
  const { patientId, loggingAs } = useSession()
  const chat = useChat(patientId, loggingAs)
  const [isOpen, setOpen] = useState(false)
  return (
    <ChatCtx.Provider value={{ ...chat, isOpen, open: () => setOpen(true), close: () => setOpen(false) }}>
      {children}
    </ChatCtx.Provider>
  )
}

export function useComposer() {
  const c = useContext(ChatCtx)
  if (!c) throw new Error('useComposer outside ChatProvider')
  return c
}

function savedLabel(item: string) {
  // backend sends "symptom: dizziness" / "medication event: Metformin"
  const [, rest] = item.split(': ')
  return rest ?? item
}

function Turn({ turn }: { turn: ChatTurn }) {
  if (turn.role === 'user') {
    return (
      <div className={`turn turn--user${turn.failed ? ' turn--failed' : ''}`}>
        <p>{turn.text}</p>
      </div>
    )
  }
  return (
    <div className="turn turn--assistant" aria-live="polite">
      {turn.urgent && (
        <div className="urgent" role="alert">
          <b>
            <PhoneCall size={18} aria-hidden="true" />
            {t(turn.urgent.level === 'critical' ? 'composer.urgent.title' : 'composer.urgent.high')}
          </b>
          <span>{turn.urgent.text}</span>
        </div>
      )}
      {turn.saved && (
        <div className="bubble-chips" style={{ marginTop: 0 }}>
          {turn.saved.length ? (
            turn.saved.map((s) => (
              <span key={s} className="chip chip--care">
                <Check size={14} aria-hidden="true" />
                {t('composer.saved')}: {savedLabel(s)}
              </span>
            ))
          ) : (
            <span className="meta">{t('composer.savedNothing')}</span>
          )}
        </div>
      )}
      {turn.notices?.map((n) => (
        <p key={n} className="notice">
          {n}
        </p>
      ))}
      {turn.text ? (
        <RichText text={turn.text} />
      ) : (
        turn.pending && (
          <span className="typing" aria-label={t('composer.thinking')}>
            <i />
            <i />
            <i />
          </span>
        )
      )}
    </div>
  )
}

export function ComposerBox({ autoFocus }: { autoFocus?: boolean }) {
  const { patient, loggingAs } = useSession()
  const { turns, busy, send } = useComposer()
  const [text, setText] = useState('')
  const [problem, setProblem] = useState('')
  const area = useRef<HTMLTextAreaElement>(null)
  const threadEnd = useRef<HTMLDivElement>(null)

  useEffect(() => {
    threadEnd.current?.scrollIntoView({ block: 'nearest' })
  }, [turns])

  const grow = () => {
    const el = area.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 180) + 'px'
  }

  const submit = async () => {
    const value = text.trim()
    if (!value || busy) return
    setProblem('')
    setText('')
    requestAnimationFrame(grow)
    const ok = await send(value)
    if (!ok) {
      setText(value)
      setProblem(t('composer.failed'))
    }
  }

  return (
    <div>
      {turns.length > 0 && (
        <div className="thread">
          {turns.map((turn) => (
            <Turn key={turn.id} turn={turn} />
          ))}
          <div ref={threadEnd} />
        </div>
      )}
      {problem && (
        <p className="notice notice--error" role="alert" style={{ marginBottom: 8 }}>
          {problem}
        </p>
      )}
      <form
        className="composer-box"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
          <textarea
            ref={area}
            value={text}
            rows={1}
            autoFocus={autoFocus}
            onChange={(e) => {
              setText(e.target.value)
              grow()
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void submit()
              }
            }}
            placeholder={t('composer.placeholder', { name: firstName(patient) })}
            aria-label={t('composer.title')}
          />
        <div className="composer-row">
          <span className="meta inline-who">
            <Avatar name={loggingAs} size="sm" />
            {t('composer.as', { name: loggingAs || '—' })}
          </span>
          <button
            type="submit"
            className="btn btn--ink btn--small btn--icon"
            disabled={!text.trim() || busy}
            aria-label={t('composer.send')}
          >
            <SendHorizontal size={18} aria-hidden="true" />
          </button>
        </div>
      </form>
      <p className="meta" style={{ padding: '8px 4px 0' }}>
        {t('composer.hint')}
      </p>
    </div>
  )
}

/** Phone: the composer opens as a sheet from the central Log tab. */
export function ComposerSheet() {
  const { isOpen, close } = useComposer()
  if (!isOpen) return null
  return (
    <Sheet title={t('composer.title')} onClose={close} stone>
      <ComposerBox autoFocus />
      <p className="meta" style={{ padding: '6px 4px 0' }}>
        {t('composer.privacy')}
      </p>
    </Sheet>
  )
}
