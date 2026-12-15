import { useEffect, useState } from 'react'
import Icon from '../lib/icons.jsx'

const PERIOD = 2.2                       // seconds for one demo rep
const MORPH = 0.7, REPS = 2, HOLD = 0.6  // change pose, do the reps, pause
const SLOT = MORPH + REPS * PERIOD + HOLD

const STAND = { toe: [182, 334], ankle: [150, 332], knee: [153, 256], hip: [148, 180], shoulder: [153, 102], head: [158, 64] }

// each exercise gives the joint positions for depth 0 (start) to 1 (deepest point), side view
const mix = (a, b, d) => Object.fromEntries(Object.keys(a).map((k) => [k, [a[k][0] + (b[k][0] - a[k][0]) * d, a[k][1] + (b[k][1] - a[k][1]) * d]]))
const DEMOS = [
  {
    name: 'Squat', praise: '✓ Good depth', angle: ['hip', 'knee', 'ankle'],
    pose: (d) => mix(
      { ...STAND, elbow: [158, 148], wrist: [164, 192] },
      { toe: [182, 334], ankle: [150, 332], knee: [198, 262], hip: [118, 250], shoulder: [168, 178], head: [190, 142], elbow: [214, 196], wrist: [262, 190] }, d),
  },
  {
    name: 'Push-up', praise: '✓ Chest low', angle: ['shoulder', 'elbow', 'wrist'],
    pose: (d) => mix(
      { toe: [36, 334], ankle: [46, 312], knee: [96, 297], hip: [146, 282], shoulder: [222, 258], head: [264, 242], elbow: [227, 296], wrist: [228, 334] },
      { toe: [36, 334], ankle: [46, 314], knee: [96, 309], hip: [146, 305], shoulder: [218, 298], head: [262, 289], elbow: [186, 308], wrist: [228, 334] }, d),
  },
  {
    name: 'Biceps curl', praise: '✓ Full curl', angle: ['shoulder', 'elbow', 'wrist'], weight: true,
    pose: (d) => {
      const elbow = [156, 160]
      const turn = ((80 - 140 * d) * Math.PI) / 180 // the forearm swings up around the elbow
      return { ...STAND, elbow, wrist: [elbow[0] + 56 * Math.cos(turn), elbow[1] + 56 * Math.sin(turn)] }
    },
  },
]
const BONES = [['head', 'shoulder'], ['shoulder', 'hip'], ['hip', 'knee'], ['knee', 'ankle'], ['ankle', 'toe'],
  ['shoulder', 'elbow'], ['elbow', 'wrist']]

function jointAngle(a, b, c) {
  const u = [a[0] - b[0], a[1] - b[1]], v = [c[0] - b[0], c[1] - b[1]]
  const cos = (u[0] * v[0] + u[1] * v[1]) / (Math.hypot(...u) * Math.hypot(...v))
  return Math.round((Math.acos(Math.max(-1, Math.min(1, cos))) * 180) / Math.PI)
}

// An animation that shows the idea: skeleton, joint angle and rep count. It is not a live camera.
function Demo() {
  const [t, setT] = useState(0)
  const [skip, setSkip] = useState(0) // time jump when a dot is clicked
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame
    const start = performance.now()
    const tick = (now) => { setT((now - start) / 1000); frame = requestAnimationFrame(tick) }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [])

  const time = Math.max(0, t + skip)
  const slot = Math.floor(time / SLOT)
  const current = slot % DEMOS.length
  const local = time - slot * SLOT
  const demo = DEMOS[current]
  const moving = local - MORPH // negative while changing from the previous exercise
  const depth = moving > 0 && moving < REPS * PERIOD ? (1 - Math.cos((2 * Math.PI * moving) / PERIOD)) / 2 : 0
  const reps = Math.max(0, Math.min(REPS, Math.floor(moving / PERIOD)))

  let j = demo.pose(depth)
  if (slot > 0 && local < MORPH) {
    const k = local / MORPH
    j = mix(DEMOS[(slot - 1) % DEMOS.length].pose(0), j, k * k * (3 - 2 * k))
  }
  const [a, b, c] = demo.angle

  return (
    <div className="demo">
      <div className="demostage">
      <div className="orbit" />
      <svg viewBox="0 0 320 370" role="img" aria-label={`Demo animation of ${demo.name}`}>
        <defs>
          {/* userSpaceOnUse so that perfectly straight lines still get the colours */}
          <linearGradient id="bone" gradientUnits="userSpaceOnUse" x1="40" y1="40" x2="280" y2="340">
            <stop offset="0" stopColor="#ff6b4a" /><stop offset=".55" stopColor="#f0407a" /><stop offset="1" stopColor="#8b6cff" />
          </linearGradient>
        </defs>
        <ellipse cx="160" cy="346" rx="135" ry="10" className="floor" />
        {BONES.map(([p, q]) => (
          <line key={p + q} x1={j[p][0]} y1={j[p][1]} x2={j[q][0]} y2={j[q][1]}
                stroke="url(#bone)" strokeWidth="13" strokeLinecap="round" />
        ))}
        <circle cx={j.head[0]} cy={j.head[1]} r="23" fill="url(#bone)" />
        {['shoulder', 'elbow', 'wrist', 'hip', 'knee', 'ankle'].map((k) => (
          <circle key={k} className="joint" cx={j[k][0]} cy={j[k][1]} r="6" />
        ))}
        {demo.weight && <circle className="weight" cx={j.wrist[0]} cy={j.wrist[1]} r="14" />}
        <text x={j[b][0] + 18} y={j[b][1] - 8} className="angle">{jointAngle(j[a], j[b], j[c])}°</text>
      </svg>
      </div>
      <div className="float reps-card"><strong key={`${slot}-${reps}`}>{reps}</strong><span>reps</span></div>
      <div className="picker">
        {DEMOS.map((d, i) => (
          <button key={d.name} className={i === current ? 'on' : ''} onClick={() => setSkip((slot + ((i - current + 3) % 3)) * SLOT - t + 0.01)}>
            {d.name}
          </button>
        ))}
      </div>
    </div>
  )
}

export default function Hero({ onLive, onUpload }) {
  return (
    <section className="hero">
      <i className="blob one" /><i className="blob two" />
      <div className="herotext">
        <p className="kicker rise">Your pocket AI trainer</p>
        <h1>Every rep<br /><span>counts.</span></h1>
        <p className="lead rise">Point your camera and move. AI watches your form, counts your reps and coaches you like a trainer would.</p>
        <div className="herobuttons rise">
          <button className="cta" onClick={onLive}><Icon name="camera" size={20} />Start live workout</button>
          <button className="ghost" onClick={onUpload}><Icon name="upload" size={20} />Analyze a video</button>
        </div>
        <ul className="facts rise">
          <li><strong>33</strong>body points</li>
          <li><strong>3</strong>exercises</li>
          <li><strong>AI</strong>auto detect</li>
        </ul>
      </div>
      <Demo />
    </section>
  )
}
