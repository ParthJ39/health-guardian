import type { ReactNode } from 'react'

// AI replies arrive as light markdown. Render only what they use (paragraphs,
// "- " bullets and **bold**) and show everything else as plain text.

export function bold(text: string): ReactNode[] {
  return text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))
}

export function RichText({ text, className }: { text: string; className?: string }) {
  const blocks: ReactNode[] = []
  let bullets: string[] = []
  const flush = () => {
    if (!bullets.length) return
    blocks.push(
      <ul key={blocks.length}>
        {bullets.map((b, i) => (
          <li key={i}>{bold(b)}</li>
        ))}
      </ul>,
    )
    bullets = []
  }
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    const m = line.match(/^[-*•]\s+(.*)$/)
    if (m) {
      bullets.push(m[1])
      continue
    }
    flush()
    if (line) blocks.push(<p key={blocks.length}>{bold(line)}</p>)
  }
  flush()
  return <div className={`rich ${className ?? ''}`}>{blocks}</div>
}
