import { useCallback, useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { WS_BASE } from './api'

// Streams a message to the Guardian agent over the backend WebSocket:
// metadata (what was saved, alert level) -> content chunks -> end.

export interface ChatTurn {
  id: string
  role: 'user' | 'assistant'
  text: string
  who?: string
  saved?: string[]
  urgent?: { level: string; text: string }
  notices?: string[]
  pending?: boolean
  failed?: boolean
}

interface Metadata {
  type: 'metadata'
  logged?: string[]
  status?: 'saved' | 'unread' | 'not_saved' | 'duplicate'
}

const newId = () => Math.random().toString(36).slice(2)

export function useChat(patientId: string | undefined, loggingAs: string) {
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [busy, setBusy] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const sessionId = useRef(newId())
  const qc = useQueryClient()

  // A new patient starts a new conversation.
  useEffect(() => {
    setTurns([])
    wsRef.current?.close()
    wsRef.current = null
  }, [patientId])

  useEffect(() => () => wsRef.current?.close(), [])

  const connect = useCallback(
    () =>
      new Promise<WebSocket>((resolve, reject) => {
        const open = wsRef.current
        if (open && open.readyState === WebSocket.OPEN) return resolve(open)
        const ws = new WebSocket(`${WS_BASE}/ws/chat/${sessionId.current}`)
        const timer = setTimeout(() => reject(new Error('timeout')), 6000)
        ws.onopen = () => {
          clearTimeout(timer)
          wsRef.current = ws
          resolve(ws)
        }
        ws.onerror = () => {
          clearTimeout(timer)
          reject(new Error('ws'))
        }
      }),
    [],
  )

  const send = useCallback(
    async (text: string): Promise<boolean> => {
      if (!patientId || !text.trim() || busy) return false
      const userTurn: ChatTurn = { id: newId(), role: 'user', text, who: loggingAs }
      const reply: ChatTurn = { id: newId(), role: 'assistant', text: '', pending: true }
      const history = turns
        .filter((x) => !x.failed && !x.pending)
        .map((x) => ({ role: x.role, content: x.text }))
      setTurns((prev) => [...prev, userTurn, reply])
      setBusy(true)

      const patch = (p: Partial<ChatTurn>) =>
        setTurns((prev) => prev.map((x) => (x.id === reply.id ? { ...x, ...p } : x)))

      let ws: WebSocket
      try {
        ws = await connect()
      } catch {
        setTurns((prev) => prev.filter((x) => x.id !== reply.id).map((x) => (x.id === userTurn.id ? { ...x, failed: true } : x)))
        setBusy(false)
        return false
      }

      return new Promise<boolean>((resolve) => {
        let acc = ''
        const notices: string[] = []
        ws.onmessage = (ev) => {
          let msg: Metadata | { type: 'urgent'; level: string; text: string } | { type: 'notice'; text: string } | { type: 'content'; chunk: string } | { type: 'end' } | { type: 'error'; message: string }
          try {
            msg = JSON.parse(ev.data)
          } catch {
            return
          }
          if (msg.type === 'metadata') {
            // Only a message that was really saved may say so.
            if (msg.status === 'saved') patch({ saved: msg.logged ?? [] })
          } else if (msg.type === 'urgent') {
            patch({ urgent: { level: msg.level, text: msg.text } })
          } else if (msg.type === 'notice') {
            notices.push(msg.text)
            patch({ notices: [...notices] })
          } else if (msg.type === 'content') {
            acc += msg.chunk
            patch({ text: acc })
          } else if (msg.type === 'error') {
            acc = acc || msg.message
            patch({ text: acc })
          } else if (msg.type === 'end') {
            patch({ pending: false })
            setBusy(false)
            void qc.invalidateQueries({ queryKey: ['timeline', patientId] })
            void qc.invalidateQueries({ queryKey: ['doses', patientId] })
            resolve(true)
          }
        }
        ws.onclose = () => {
          wsRef.current = null
          setBusy((b) => {
            if (b) {
              patch({ pending: false, failed: !acc })
              resolve(!!acc)
            }
            return false
          })
        }
        ws.send(JSON.stringify({ message: text, patient_id: patientId, chat_history: history, logged_by: loggingAs }))
      })
    },
    [patientId, loggingAs, busy, turns, connect, qc],
  )

  return { turns, busy, send }
}
