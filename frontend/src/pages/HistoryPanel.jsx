import { useCallback, useEffect, useState } from 'react'
import { LABELS } from '../lib/labels.js'
import Icon from '../lib/icons.jsx'
import { api } from '../lib/api.js'

const SHORT = { squat: 'SQ', push_up: 'PU', biceps_curl: 'BC' }

export default function HistoryPanel({ user, token }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const name = user.trim() || 'Guest'

  const load = useCallback(() => {
    setError('')
    api(`/api/history?user=${encodeURIComponent(name)}`, { token }).then(setData).catch((e) => setError(e.message))
  }, [name, token])

  useEffect(load, [load])

  async function clear() {
    if (!window.confirm(`Permanently delete all saved workouts for ${name}?`)) return
    await api(`/api/history?user=${encodeURIComponent(name)}`, { method: 'DELETE', token })
    load()
  }

  if (error) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>
  if (!data.sessions.length) {
    return (
      <div className="stage empty">
        <Icon name="chart" size={46} />
        <strong>No workouts yet, {name}</strong>
        <small>Finish your first set and your progress will show up here.</small>
      </div>
    )
  }

  const recent = data.sessions.slice(0, 14).reverse() // oldest -> newest for the chart
  const max = Math.max(...recent.map((s) => s.reps), 1)
  const goodShare = Math.round((100 * data.stats.good_form_sessions) / data.stats.sessions)

  return (
    <div>
      <h1 className="page">{name}’s <span>progress</span></h1>
      <div className="tiles">
        <div><span>Workouts</span><strong>{data.stats.sessions}</strong></div>
        <div><span>Total reps</span><strong>{data.stats.total_reps}</strong></div>
        <div className="ringtile">
          <div className="ring" style={{ '--p': goodShare }}><b>{goodShare}%</b></div>
          <span>Good form<br />{data.stats.good_form_sessions} of {data.stats.sessions} workouts</span>
        </div>
      </div>

      <section className="panel">
        <h2>Reps per workout</h2>
        <div className="chart">
          {recent.map((s) => (
            <div key={s.id} className="col" title={`${LABELS[s.exercise]}: ${s.reps} reps, ${s.created_at.slice(0, 10)}`}>
              <div className="track">
                <div className={`bar ${s.exercise}`} style={{ height: `${(s.reps / max) * 100}%` }}><span>{s.reps}</span></div>
              </div>
              <small>{SHORT[s.exercise]}</small>
            </div>
          ))}
        </div>
        <p className="legend"><i className="squat" />SQ Squat <i className="push_up" />PU Push-up <i className="biceps_curl" />BC Biceps curl</p>
      </section>

      <section className="panel scroll">
        <h2>Recent workouts</h2>
        <table>
          <thead><tr><th>Date</th><th>Exercise</th><th>Reps</th><th>Form</th><th>Coach feedback</th></tr></thead>
          <tbody>
            {data.sessions.map((s) => (
              <tr key={s.id}>
                <td>{s.created_at.replace('T', ' ').slice(0, 16)}</td>
                <td>{LABELS[s.exercise]}</td><td>{s.reps}</td><td>{s.form}</td><td>{s.feedback}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <button onClick={clear}>Delete my history</button>
      </section>
    </div>
  )
}
