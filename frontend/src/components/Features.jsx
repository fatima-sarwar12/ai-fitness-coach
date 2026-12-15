import { useEffect, useRef } from 'react'
import Icon from '../lib/icons.jsx'

const PHOTOS = [
  ['squat', '/img/squat.jpg', 'Squat', 'Legs and glutes'],
  ['push_up', '/img/pushup.jpg', 'Push-up', 'Chest and core'],
  ['biceps_curl', '/img/curl.jpg', 'Biceps curl', 'Arms'],
]

const STEPS = [
  ['camera', 'Set up', 'Stand 2 to 3 metres away, side on.'],
  ['bolt', 'Move', 'The coach counts and corrects you live.'],
  ['chart', 'Improve', 'Read your result and watch yourself grow.'],
]

// each feature has a tiny picture of what it looks like in the app
const EVERYONE = [
  ['Live coach', 'Counts your reps on the webcam, with a 3-2-1 start.', '#ff6b4a',
    <div className="art-count"><b>3</b><b>2</b><b>1</b><em>GO</em></div>],
  ['Video analysis', 'Upload a workout video and get reps and a form check.', '#8b6cff',
    <div className="art-video"><span /><i><u /></i></div>],
  ['Auto detect', 'Our BiLSTM model recognises squat, push-up or curl.', '#0fa89a',
    <div className="art-chips"><span className="on">Squat ✓</span><span>Push-up</span><span>Curl</span></div>],
  ['Form coaching', 'Warns you about shallow or unfinished reps.', '#ffb020',
    <div className="art-tip">⚠ Go a little deeper</div>],
  ['Sets and reps', 'Choose your own limit, or train without one.', '#f0407a',
    <div className="art-sets"><b>3</b><small>sets</small><em>×</em><b>10</b><small>reps</small></div>],
  ['Progress', 'Charts and history of your saved workouts.', '#4da3ff',
    <div className="art-bars">{[35, 55, 45, 70, 62, 90].map((h, i) => <i key={i} style={{ height: `${h}%` }} />)}</div>],
]

const PROFILE = [
  ['🔥', 'Streaks', 'Days in a row you trained.'],
  ['🎯', 'Your goals', 'Daily reps and workout days.'],
  ['✅', 'Daily tasks', 'Three tasks that tick themselves.'],
  ['💡', 'Suggestions', 'Advice from your own history.'],
]

export default function Features({ loggedIn, onCreate, onPick }) {
  const root = useRef(null)

  // blocks slide in as they scroll into view
  useEffect(() => {
    const items = root.current.querySelectorAll('.reveal')
    if (!('IntersectionObserver' in window)) return items.forEach((el) => el.classList.add('seen'))
    const watcher = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('seen'); watcher.unobserve(e.target) } })
    }, { threshold: 0.1 })
    items.forEach((el) => watcher.observe(el))
    return () => watcher.disconnect()
  }, [])

  return (
    <section className="about" ref={root}>
      <header className="abouthead reveal">
        <p className="kicker">Train smarter</p>
        <h2>Choose a move and <span>start now</span></h2>
      </header>

      <div className="photos">
        {PHOTOS.map(([id, src, title, sub]) => (
          <button key={id} className={`photo reveal ${id}`} onClick={() => onPick(id)}>
            <img src={src} alt={`${title} being performed`} loading="lazy" />
            <span className="shade">
              <strong>{title}</strong>
              <small>{sub}</small>
              <em>Try it →</em>
            </span>
          </button>
        ))}
      </div>

      <div className="steps">
        {STEPS.map(([icon, title, text], i) => (
          <div key={title} className="step reveal">
            <span className="num">{i + 1}</span>
            <Icon name={icon} size={30} />
            <strong>{title}</strong>
            <small>{text}</small>
          </div>
        ))}
      </div>

      <header className="abouthead reveal">
        <p className="kicker">Everything inside</p>
        <h2>What you <span>can do</span></h2>
      </header>
      <div className="features">
        {EVERYONE.map(([title, text, color, art]) => (
          <article key={title} className="reveal" style={{ '--c': color }}>
            <div className="art" aria-hidden="true">{art}</div>
            <h3>{title}</h3>
            <p>{text}</p>
          </article>
        ))}
      </div>

      <div className="promo reveal">
        <div className="promotext">
          <p className="kicker">{loggedIn ? 'Unlocked' : 'Free and optional'}</p>
          <h2>{loggedIn ? 'Your profile extras' : <>Build a <span>streak</span> with a profile</>}</h2>
          <ul>
            {PROFILE.map(([emoji, title, text]) => (
              <li key={title}><i>{emoji}</i><div><strong>{title}</strong><small>{text}</small></div></li>
            ))}
          </ul>
          {!loggedIn && <button className="cta" onClick={onCreate}>Create profile</button>}
        </div>
        <div className="phone" aria-hidden="true">
          <small>Example week</small>
          <div className="flame">🔥</div>
          <strong>5 day streak</strong>
          <div className="week">
            {['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d, i) => <span key={i} className={i < 5 ? 'on' : ''}>{d}</span>)}
          </div>
          <div className="goalbar"><i /></div>
          <small>24 of 30 reps today</small>
        </div>
      </div>
    </section>
  )
}
