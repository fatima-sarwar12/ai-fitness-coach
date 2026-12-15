import { useEffect, useState } from 'react'

const clock = (s) => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`
const KIND = { ok: 'Clean', bad: 'Form problem', half: 'Half rep' }

// what happened in one attempt, in plain words
function explain(r) {
  const reached = `You reached ${r.angle}°, a full rep needs ${r.target}° or less.`
  if (r.kind === 'half') return `Half rep: you started the movement but stopped early. ${reached} It is not counted.`
  if (r.kind === 'bad') return `${r.tips.map((t) => t[0].toUpperCase() + t.slice(1)).join('. ')}. ${reached}`
  return `Full and clean. ${reached}`
}

// What to improve next, a timeline of the whole set, and how every attempt went.
export default function RepReport({ result }) {
  const { reps = [], suggestions = [], suggestions_source: source, duration_s: duration = 0 } = result
  const firstProblem = reps.find((r) => r.kind !== 'ok')
  const [picked, setPicked] = useState(null)
  useEffect(() => setPicked(null), [result])
  const shown = reps.find((r) => r.n === picked) ?? firstProblem ?? reps[0]
  const count = (kind) => reps.filter((r) => r.kind === kind).length

  // the bar covers the whole set; a rep still going when the set ended runs to the end
  const lastEnd = Math.max(0, ...reps.map((r) => (r.start ?? 0) + (r.seconds ?? 0)))
  const total = Math.max(duration, lastEnd, 1)
  const placed = reps.filter((r) => r.start !== null)

  return (
    <>
      {suggestions.length > 0 && (
        <div className="advice">
          <h4>{source === 'llm' ? '✨ AI coach suggestions' : '💡 Coach suggestions'}</h4>
          <ol>{suggestions.map((s) => <li key={s}>{s}</li>)}</ol>
        </div>
      )}
      {reps.length > 0 && (
        <div className="repreport">
          <h4>Your set, step by step</h4>
          <div className="legend">
            <span className="ok">✓ {count('ok')} clean</span>
            <span className="bad">⚠ {count('bad')} form problem</span>
            <span className="half">½ {count('half')} half</span>
          </div>

          {placed.length > 0 && (
            <div className="timeline" role="group" aria-label="Timeline of the set">
              <div className="track">
                {placed.map((r) => (
                  <button key={r.n} className={`${r.kind} ${shown?.n === r.n ? 'on' : ''}`}
                          style={{ left: `${(100 * r.start) / total}%`, width: `${Math.max(3, (100 * (r.seconds ?? total - r.start)) / total)}%` }}
                          onClick={() => setPicked(r.n)} aria-label={`Rep ${r.n}, ${KIND[r.kind]}, at ${clock(r.start)}`}>
                    {r.n}
                  </button>
                ))}
              </div>
              <div className="axis"><span>0:00</span><span>{clock(total / 2)}</span><span>{clock(total)}</span></div>
            </div>
          )}

          {shown && (
            <article className={`detail ${shown.kind}`}>
              {shown.image && <img src={`data:image/jpeg;base64,${shown.image}`} alt={`Lowest point of rep ${shown.n}`} />}
              <div>
                <strong>Rep {shown.n} · {KIND[shown.kind]}{shown.start !== null ? ` · at ${clock(shown.start)}` : ''}</strong>
                <p>{explain(shown)}</p>
                {shown.seconds ? <small>It took {shown.seconds} seconds.</small> : null}
              </div>
            </article>
          )}

          <div className="repcards">
            {reps.map((r, i) => (
              <button key={r.n} className={`${r.kind} ${shown?.n === r.n ? 'on' : ''}`}
                      style={{ animationDelay: `${Math.min(i, 12) * 60}ms` }} onClick={() => setPicked(r.n)}>
                <strong>{r.kind === 'ok' ? '✓' : r.kind === 'half' ? '½' : '⚠'} Rep {r.n}</strong>
                <small>{KIND[r.kind]}{r.seconds ? ` · ${r.seconds} s` : ''}</small>
                <small className="deg">{r.angle}° <i>/ {r.target}°</i></small>
                <span className="gauge"><i style={{ width: `${Math.min(100, (100 * r.target) / Math.max(r.angle, 1))}%` }} /></span>
              </button>
            ))}
          </div>
          <p className="muted hint">The angle is the bend of your knee or elbow: smaller means deeper. Tap a rep to see it.</p>
        </div>
      )}
    </>
  )
}
