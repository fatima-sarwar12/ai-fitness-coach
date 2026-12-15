import Summary from './Summary.jsx'
import { LABELS } from '../lib/labels.js'
import VoiceButton from './VoiceButton.jsx'
import RepReport from './RepReport.jsx'

// End of a live workout: one set shows the normal summary, several sets show a table as well.
export default function SessionResult({ results, goal, sets }) {
  if (results.length === 1) return <Summary result={results[0]} goal={goal} showTime />

  const total = results.reduce((n, r) => n + r.summary.reps, 0)
  const time = results.reduce((n, r) => n + r.duration_s, 0)
  const last = results.at(-1)
  return (
    <section className="summary">
      <h2>{sets && results.length >= sets ? 'All sets complete! 🎉' : 'Workout complete'}</h2>
      <div className="result">
        <div className="reps"><strong>{total}</strong><span>total reps</span></div>
        <div className="detail">
          <h3>{LABELS[last.summary.exercise] ?? 'Workout'}</h3>
          <p className="muted">{results.length} sets · {Math.round(time)} seconds of exercise</p>
        </div>
      </div>
      <table>
        <thead><tr><th>Set</th><th>Exercise</th><th>Reps</th><th>Form</th></tr></thead>
        <tbody>
          {results.map((r, i) => (
            <tr key={i}>
              <td>{i + 1}</td><td>{LABELS[r.summary.exercise] ?? '-'}</td>
              <td>{r.summary.reps}{goal ? ` / ${goal}` : ''}</td><td>{r.summary.form}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="coach">
        <small>Coach says about your last set</small>
        <p>{last.feedback}</p>
        {last.audio && <VoiceButton key={last.audio} audio={last.audio} />}
      </div>
      <p className="muted">Details of your last set:</p>
      <RepReport result={last} />
    </section>
  )
}
