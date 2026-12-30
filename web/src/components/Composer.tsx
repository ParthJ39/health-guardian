import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, Mic, PhoneCall, SendHorizontal, Square } from 'lucide-react'
import { t } from '../i18n'
import { api } from '../lib/api'
import { useChat, type ChatTurn } from '../lib/chat'
import { firstName, useSession } from '../lib/session'
import { MicDenied, startRecording } from '../lib/voice'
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

const URGENT = new Set(['high', 'critical'])

function savedLabel(item: string) {
  // backend sends "symptom: dizziness" / "medication event: Metformin"
  const [, rest] = item.split(': ')
  return rest ?? item
}

function Turn({ turn }: { turn: ChatTurn }) {
  const { patient } = useSession()
  if (turn.role === 'user') {
    return (
      <div className={`turn turn--user${turn.failed ? ' turn--failed' : ''}`}>
        <p>{turn.text}</p>
      </div>
    )
  }
  return (
    <div className="turn turn--assistant" aria-live="polite">
      {turn.alert && URGENT.has(turn.alert) && (
        <div className="urgent" role="alert">
          <b>
            <PhoneCall size={18} aria-hidden="true" />
            {t('composer.urgent.title')}
          </b>
          <span>{t('composer.urgent.body', { name: firstName(patient) })}</span>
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

type Voice = 'idle' | 'recording' | 'transcribing'

export function ComposerBox({ autoFocus }: { autoFocus?: boolean }) {
  const { patient, loggingAs } = useSession()
  const { turns, busy, send } = useComposer()
  const [text, setText] = useState('')
  const [voice, setVoice] = useState<Voice>('idle')
  const [problem, setProblem] = useState('')
  const rec = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const threadEnd = useRef<HTMLDivElement>(null)

  useEffect(() => {
    threadEnd.current?.scrollIntoView({ block: 'nearest' })
  }, [turns])
  useEffect(() => () => rec.current?.cancel(), [])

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

  const toggleVoice = async () => {
    setProblem('')
    if (voice === 'recording' && rec.current) {
      setVoice('transcribing')
      try {
        const wav = await rec.current.stop()
        const said = await api.transcribe(wav)
        setText((v) => (v ? v + ' ' : '') + said)
        requestAnimationFrame(() => {
          grow()
          area.current?.focus()
        })
      } catch {
        setProblem(t('composer.voiceFailed'))
      } finally {
        rec.current = null
        setVoice('idle')
      }
      return
    }
    try {
      rec.current = await startRecording()
      setVoice('recording')
    } catch (e) {
      setProblem(e instanceof MicDenied ? t('composer.micDenied') : t('composer.voiceFailed'))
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
        {voice === 'recording' ? (
          <div className="rec" role="status">
            <span className="rec-dot" aria-hidden="true" />
            <span>{t('composer.listening')}</span>
          </div>
        ) : (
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
            disabled={voice === 'transcribing'}
          />
        )}
        <div className="composer-row">
          <span className="meta inline-who">
            <Avatar name={loggingAs} size="sm" />
            {voice === 'transcribing' ? t('composer.transcribing') : t('composer.as', { name: loggingAs || '—' })}
          </span>
          <button
            type="button"
            className={`btn btn--small${voice === 'recording' ? ' btn--danger' : ''}`}
            onClick={toggleVoice}
            disabled={voice === 'transcribing' || busy}
          >
            {voice === 'recording' ? <Square size={16} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
            {voice === 'recording' ? t('composer.stop') : t('composer.speak')}
          </button>
          <button
            type="submit"
            className="btn btn--ink btn--small btn--icon"
            disabled={!text.trim() || busy || voice !== 'idle'}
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
