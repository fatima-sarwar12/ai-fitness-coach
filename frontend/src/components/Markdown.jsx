import { Fragment } from 'react'

// Chat answers come with a little markdown: **bold**, numbered lists and bullet lists.
// This turns them into proper text, so no stars or hashes show up. Nothing is inserted as HTML.
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)/g).map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>
    if (/^\*[^*\s][^*]*\*$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>
    if (/^`[^`]+`$/.test(part)) return <code key={i}>{part.slice(1, -1)}</code>
    return <Fragment key={i}>{part}</Fragment>
  })
}

export default function Markdown({ text }) {
  const blocks = []
  for (const raw of String(text).split('\n')) {
    const line = raw.trim()
    if (!line) continue
    const num = line.match(/^(\d+)[.)]\s+(.*)$/)
    const bullet = line.match(/^[-*•]\s+(.*)$/)
    const head = line.match(/^#{1,6}\s+(.*)$/)
    const kind = num ? 'ol' : bullet ? 'ul' : head ? 'h' : 'p'
    const body = num ? num[2] : bullet ? bullet[1] : head ? head[1] : line
    const last = blocks.at(-1)
    if ((kind === 'ol' || kind === 'ul') && last?.type === kind) last.items.push(body)
    else blocks.push(kind === 'ol' || kind === 'ul' ? { type: kind, items: [body] } : { type: kind, body })
  }
  return blocks.map((b, i) => {
    if (b.type === 'ol') return <ol key={i}>{b.items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ol>
    if (b.type === 'ul') return <ul key={i}>{b.items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ul>
    if (b.type === 'h') return <p key={i}><strong>{inline(b.body)}</strong></p>
    return <p key={i}>{inline(b.body)}</p>
  })
}
