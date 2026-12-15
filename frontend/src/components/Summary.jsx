import { useState } from 'react'
import { LABELS } from '../lib/labels.js'
import VoiceButton from './VoiceButton.jsx'
import RepReport from './RepReport.jsx'
import Icon from '../lib/icons.jsx'

// You changed exercise during one set: one tab per exercise, the one with most reps opens first.
export default function Summary({ result, goal = 0, showTime = false }) {
  const parts = result.parts ?? []
  const [open, setOpen] = useState(result.main ?? 0)
  if (parts.length < 2) return <SummaryOne result={result} goal={goal} showTime={showTime} />
  return (
    <>
      <div className="parttabs" role="tablist" aria-label="Exercises in this workout">
        {parts.map((r, i) => (
          <button key={i} role="tab" aria-selected={open === i} className={open === i ? 'on' : ''} onClick={() => setOpen(i)}>
            <Icon name={r.summary.exercise} size={18} /> {LABELS[r.summary.exercise] ?? 'Exercise'} <b>{r.summary.reps}</b>
          </button>
        ))}
      </div>
      <SummaryOne key={open} result={parts[open]} goal={goal} showTime={showTime} />
    </>
  )
}

function SummaryOne({ result, goal = 0 }) {
  const { summary, feedback, source, saved, audio, duration_s, note } = result
  const issues = Object.entries(summary.issues)
  const good = summary.form === 'Good'
  const reached = goal > 0 && summary.reps >= goal
  const title = summary.reps === 0 ? 'Workout ended' : reached ? 'Target reached! 🎉' : 'Workout complete'
  const totalReps = (result.reps ?? []).length || summary.reps
  const cleanReps = result.reps?.length ? result.reps.filter((r) => r.issues.length === 0).length : summary.reps - Object.values(summary.issues).reduce((a, b) => a + b, 0)
  const fill = summary.reps === 0 ? 0 : goal ? Math.min(100, (100 * summary.reps) / goal) : 100
  return (
    <section className="summary">
      <div className="board">
        <div className="boardtop">
          <span className="boardicon">{summary.exercise ? <Icon name={summary.exercise} size={26} /> : '?'}</span>
          <div>
            <small>{title}</small>
            <h3>{LABELS[summary.exercise] ?? 'Exercise not detected'}</h3>
          </div>
          {summary.reps > 0 && <span className={`verdict ${good ? 'good' : 'warn'}`}>{good ? '✓ Good form' : '! Needs work'}</span>}
        </div>
        <div className="tiles3">
          <div className="tile main"><strong>{summary.reps}</strong><span>{goal ? `of ${goal} reps` : 'reps'}</span>
            {goal > 0 && <i style={{ '--p': fill }} />}</div>
          <div className="tile"><strong>{summary.reps ? `${cleanReps}/${totalReps}` : '-'}</strong><span>clean reps</span></div>
          <div className="tile"><strong>{Math.round(duration_s)}<em>s</em></strong><span>time</span></div>
        </div>
      </div>      {issues.length > 0 && (
        <ul className="fixlist">{issues.map(([k, v]) => <li key={k}><b>{v}×</b>{k.replaceAll('_', ' ')}</li>)}</ul>
      )}
      <div className="coachmsg">
        <span className="coachface" aria-hidden="true"><Icon name="bolt" size={20} /></span>
        <div>
          <small>{source === 'llm' ? 'AI coach says' : 'Coach says'}</small>
          <p>{feedback}</p>
          {audio && <VoiceButton audio={audio} />}
        </div>
      </div>
      <RepReport result={result} />
      <p className={`savedline ${saved ? 'ok' : ''}`}>{saved ? '✓ Saved to your progress' : note || 'No complete rep was counted, so this was not saved.'}</p>
    </section>
  )
}
