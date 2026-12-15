import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api } from '../lib/api.js'
import Markdown from './Markdown.jsx'

const STARTERS = [
  'How do I do a squat correctly?',
  'How do I do a proper push-up?',
  'How do I do a biceps curl without swinging?',
  'Make me a beginner workout plan',
  'Why are my reps not counted?',
  'My knees hurt in squats, what should I do?',
  'How long should I rest between sets?',
  'Best warm-up before a workout',
  'How can I build a daily workout habit?',
  'How should I place the camera?',
]
const REASONS = {
  no_key: 'Offline answers: no API key added yet.',
  bad_key: 'Offline answers: the API key was rejected.',
  limit: 'Offline answers: the free limit is reached, try again later.',
  unreachable: 'Offline answers: the AI service could not be reached.',
}
const HELLO = { role: 'assistant', content: 'Hello! How can I help you? 👋' }

export default function ChatWidget({ token, online }) {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(online ? '' : REASONS.no_key)
  const list = useRef(null)
  const input = useRef(null)
  const starters = useRef(null)

  useEffect(() => { if (open) input.current.focus() }, [open])

  // only the questions that fit on the screen without scrolling are shown
  useLayoutEffect(() => {
    const box = starters.current
    if (!box) return
    const fit = () => {
      const room = list.current.getBoundingClientRect().bottom - 12
      for (const b of box.children) b.hidden = false
      for (const b of box.children) b.hidden = b.getBoundingClientRect().bottom > room
    }
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [open, messages.length])
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [messages, busy, open])

  async function send(question) {
    const q = question.trim()
    if (!q || busy) return
    const next = [...messages, { role: 'user', content: q }]
    setMessages(next)
    setText('')
    setBusy(true)
    try {
      const r = await api('/api/chat', { method: 'POST', token, body: { messages: next.slice(-6) } })
      setStatus(r.source === 'llm' ? '' : REASONS[r.reason] || REASONS.unreachable)
      setMessages([...next, { role: 'assistant', content: r.text }])
    } catch {
      setMessages([...next, { role: 'assistant', content: 'I could not reach the app server. Please check that it is running.' }])
    }
    setBusy(false)
  }

  if (!open) {
    return (
      <button className="chatfab" onClick={() => setOpen(true)} aria-label="Ask the coach">
        <CoachIcon />
      </button>
    )
  }

  return (
    <section className="chat" aria-label="Trainer chat" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      <header>
        <span className="chatface"><Bubble /></span>
        <div><strong>Coach</strong><small>{status ? 'Offline mode' : 'AI trainer'}</small></div>
        {messages.length > 0 && <button onClick={() => setMessages([])}>Clear</button>}
        <button onClick={() => setOpen(false)} aria-label="Close chat">✕</button>
      </header>
      <div className="chatlist" ref={list} aria-live="polite">
        {(messages.length === 0 ? [HELLO] : messages).map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.role === 'assistant' ? <Markdown text={m.content} /> : m.content}</div>)}
        {busy && <div className="msg assistant typing" aria-label="Coach is typing"><i /><i /><i /></div>}
        {messages.length === 0 && (
          <div className="starters" ref={starters}>
            {STARTERS.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}
          </div>
        )}
      </div>
      {status && <p className="chatstatus">{status}</p>}
      <form onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <input ref={input} value={text} maxLength={600} placeholder="Type your question…" aria-label="Your question"
               onChange={(e) => setText(e.target.value)} />
        <button type="submit" disabled={busy || !text.trim()} aria-label="Send">➤</button>
      </form>
      <small className="chatnote">General fitness advice only, not medical advice.</small>
    </section>
  )
}

function Bubble() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12a8 8 0 0 1-8 8H4l2.2-2.6A8 8 0 1 1 21 12Z" /><path d="M9 12h.01M13 12h.01M17 12h.01" />
    </svg>
  )
}

// a trainer: cap, face and a whistle cord
function CoachIcon() {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 10.5a6 6 0 0 1 12 0Z" fill="currentColor" fillOpacity=".25" />
      <path d="M12 4.5v-1M12 10.5h9" />
      <circle cx="12" cy="14.5" r="4" />
      <path d="M10.6 15.4c.8.8 2 .8 2.8 0M10.5 13.6h.01M13.5 13.6h.01" />
      <path d="M5.5 21c.6-2.6 3.2-4 6.5-4s5.9 1.4 6.5 4" />
    </svg>
  )
}