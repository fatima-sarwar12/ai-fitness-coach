import { useEffect, useState } from 'react'
import { api } from '../lib/api.js'
import { LABELS } from '../lib/labels.js'
import GoalInput from '../components/GoalInput.jsx'

const Ring = ({ value, goal, label }) => (
  <div className="ringtile">
    <div className="ring" style={{ '--p': Math.min(100, (100 * value) / goal) }}><b>{value}/{goal}</b></div>
    <span>{label}</span>
  </div>
)

export default function ProfilePanel({ token, onLogout, onTrain }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [goals, setGoals] = useState(null)
  const [saved, setSaved] = useState(false)
  const [pin, setPin] = useState('')

  useEffect(() => {
    api('/api/profile', { token })
      .then((d) => { setData(d); setGoals({ daily_reps: d.daily_reps, weekly_days: d.weekly_days }) })
      .catch((e) => (e.status === 401 ? onLogout() : setError(e.message)))
  }, [token])

  async function saveGoals() {
    try {
      const d = await api('/api/profile/goals', { method: 'PUT', token, body: goals })
      setData(d); setGoals({ daily_reps: d.daily_reps, weekly_days: d.weekly_days }); setSaved(true)
    } catch (e) { setError(e.message) }
  }

  async function logout() {
    await api('/api/profile/logout', { method: 'POST', token }).catch(() => {})
    onLogout()
  }

  async function remove() {
    if (!window.confirm('Permanently delete your profile and all its workouts? This cannot be undone.')) return
    try {
      await api('/api/profile', { method: 'DELETE', token, body: { pin } })
      onLogout()
    } catch (e) { setError(e.message) }
  }

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Loading…'}</p>

  return (
    <div>
      <h1 className="page">Hi, <span>{data.name}</span></h1>
      {error && <p className="error">{error}</p>}

      <div className="tiles">
        <div className="streak">
          <span>Current streak</span>
          <strong>🔥 {data.streak} day{data.streak === 1 ? '' : 's'}</strong>
          <span>Best: {data.best_streak} · {data.workouts} workouts · {data.total_reps} reps</span>
          <div className="week" role="list" aria-label="This week">
            {data.week.map((d) => (
              <span key={d.date} role="listitem" className={`${d.done ? 'on' : ''} ${d.today ? 'today' : ''}`}
                    title={`${d.date}${d.done ? ': workout done' : d.future ? '' : d.today ? ': not done yet' : ': no workout'}`}>
                {d.day}
              </span>
            ))}
          </div>
          <div className="goalbar"><i style={{ width: `${Math.min(100, (100 * data.week.filter((d) => d.done).length) / data.weekly_days)}%` }} /></div>
          <span className="streakhint">{data.week.filter((d) => d.done).length} of {data.weekly_days} workout days this week</span>        </div>
        <Ring value={data.reps_today} goal={data.daily_reps} label="Reps today" />
        <Ring value={data.week_days} goal={data.weekly_days} label="Active days in the last 7" />
      </div>

      <div className="two">
        <section className="panel goalcard">
          <h2>Today’s goal</h2>
          <p className="goaltext">
            {data.reps_today >= data.daily_reps
              ? `🎉 Goal reached! You did ${data.reps_today} reps today.`
              : `${data.daily_reps - data.reps_today} more reps to reach today’s goal.`}
          </p>
          <div className="goalbar" role="progressbar" aria-valuemin={0} aria-valuemax={data.daily_reps} aria-valuenow={data.reps_today}>
            <i style={{ width: `${Math.min(100, (100 * data.reps_today) / data.daily_reps)}%` }} />
          </div>
          <small className="muted">{data.reps_today} of {data.daily_reps} reps · counted from your saved workouts</small>
          <p className="nextup">Try next: <b>{LABELS[data.focus]}</b>, the one you have done the least.</p>
          <button className="cta" onClick={() => onTrain(data.focus)}>Train {LABELS[data.focus]?.toLowerCase()}</button>
        </section>
        <section className="panel">
          <h2>Suggestions for you</h2>
          <ul className="tips">{data.suggestions.map((s) => <li key={s}>{s}</li>)}</ul>
          <h2>Best set</h2>
          <div className="bests">
            {Object.entries(data.bests).map(([k, v]) => <div key={k}><strong>{v}</strong><span>{LABELS[k]}</span></div>)}
          </div>
        </section>
      </div>

      <section className="panel">
        <h2>My goals</h2>
        <div className="plan">
          <GoalInput label="Reps per day" value={goals.daily_reps} max={500} step={5}
                           onChange={(v) => { setGoals({ ...goals, daily_reps: v }); setSaved(false) }} />
          <GoalInput label="Workout days per week" value={goals.weekly_days} max={7} step={1}
                           onChange={(v) => { setGoals({ ...goals, weekly_days: v }); setSaved(false) }} />
        </div>
        <div className="controls">
          <button className="cta" onClick={saveGoals}>Save goals</button>
          {saved && <span className="muted">✓ Saved</span>}
        </div>
      </section>

      <section className="panel">
        <h2>Account</h2>
        <div className="controls">
          <button onClick={logout}>Log out</button>
          <input type="password" inputMode="numeric" placeholder="PIN to delete" aria-label="PIN to delete profile"
                 value={pin} maxLength={8} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} />
          <button disabled={pin.length < 4} onClick={remove}>Delete my profile</button>
        </div>
      </section>
    </div>
  )
}
