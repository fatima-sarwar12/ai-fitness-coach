import { useEffect, useRef, useState } from 'react'
import SessionResult from '../components/SessionResult.jsx'
import NumberLimit from '../components/NumberLimit.jsx'
import { LABELS } from '../lib/labels.js'
import Icon from '../lib/icons.jsx'
import VoiceButton from '../components/VoiceButton.jsx'

// shown on screen the moment a rep has a form problem
const TIPS = {
  shallow_squat: 'Go a little deeper',
  shallow_pushup: 'Lower your chest more',
  incomplete_curl: 'Curl all the way up',
  hips_not_aligned: 'Keep your hips in line',
  half_rep: 'Go all the way, do not stop halfway',
}

const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

// The camera picture is sent to the Python server on this laptop, one frame at a time.
export default function WebcamPanel({ settings, onProgress }) {
  const [phase, setPhase] = useState('off') // off -> starting -> on -> saving -> rest -> on ... -> off
  const [count, setCount] = useState(0)     // 3, 2, 1 before the coach starts
  const [goal, setGoal] = useState(10)      // reps per set, 0 = no limit
  const [sets, setSets] = useState(3)       // number of sets, 0 = no limit
  const [done, setDone] = useState([])      // results of the finished sets
  const [rest, setRest] = useState(0)
  const [restSecs, setRestSecs] = useState(30) // chosen rest between sets, 0 = no rest
  const [seconds, setSeconds] = useState(0)
  const [frame, setFrame] = useState(null)
  const [tip, setTip] = useState('')
  const [summary, setSummary] = useState(null) // the finished workout
  const [error, setError] = useState('')
  const videoRef = useRef(null)
  const session = useRef(null)
  const exercise = useRef(settings.exercise)
  const seenIssues = useRef({})
  const tipTimer = useRef(null)
  const onSummary = useRef(null) // always the newest handler, so it sees the newest sets/goal

  function stop() {
    const s = session.current
    session.current = null
    if (s) {
      s.stream?.getTracks().forEach((t) => t.stop())
      s.socket?.close()
    }
    clearTimeout(tipTimer.current)
    setPhase('off'); setCount(0); setTip(''); setRest(0)
  }

  useEffect(() => stop, []) // turn the camera off when leaving the tab

  useEffect(() => {
    exercise.current = settings.exercise
    send({ type: 'exercise', value: settings.exercise })
  }, [settings.exercise])

  useEffect(() => {
    if (phase !== 'on') return
    const id = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(id)
  }, [phase])

  // rest between two sets, then the next set starts by itself
  useEffect(() => {
    if (phase !== 'rest') return
    if (rest <= 0) return nextSet()
    const id = setTimeout(() => setRest((r) => r - 1), 1000)
    return () => clearTimeout(id)
  }, [phase, rest])

  const reps = frame?.reps ?? 0
  const reached = (phase === 'on' || phase === 'saving') && goal > 0 && reps >= goal
  const setNumber = done.length + 1 // during a rest this is the set coming next

  // target reached: show "Set complete!" for a moment, then finish the set by itself
  useEffect(() => {
    if (!reached || phase !== 'on') return
    const id = setTimeout(finishSet, 1500)
    return () => clearTimeout(id)
  }, [reached, phase])

  function send(message) {
    const socket = session.current?.socket
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
  }

  // endAll: the user pressed "End workout", so no more sets after this one
  function finishSet(endAll = false) {
    const mine = session.current
    if (!mine || mine.paused) return
    mine.paused = true // no more frames until the next set
    mine.endAll = endAll === true
    setPhase('saving')
    send({ type: 'finish', user: settings.user, use_llm: settings.useLlm, voice: settings.voice, token: settings.token })
  }

  function endWorkout() {
    if (phase !== 'rest') return finishSet(true)
    setSummary(done); stop()
  }

  onSummary.current = (result) => {
    const mine = session.current
    // an empty last set (ended right away) is not listed
    const all = result.summary.reps > 0 || done.length === 0 ? [...done, result] : done
    setDone(all)
    if (mine.endAll || (sets > 0 && all.length >= sets)) {
      setSummary(all); stop() // camera off, results on screen
      return
    }
    // keep the exercise that was detected, so the next set does not have to detect it again
    if (result.summary.exercise) send({ type: 'exercise', value: result.summary.exercise })
    if (restSecs === 0) { nextSet(); return } // no rest: the next set starts right away
    setRest(restSecs); setPhase('rest')
  }

  function nextSet() {
    const mine = session.current
    if (!mine) return
    send({ type: 'reset' }) // counter and set timer start from zero
    seenIssues.current = {}
    setFrame(null); setSeconds(0); setTip(''); setRest(0); setPhase('on')
    mine.paused = false
    mine.sendFrame()
  }

  function checkForm(issues = {}) {
    const worse = Object.keys(issues).find((k) => issues[k] > (seenIssues.current[k] ?? 0))
    seenIssues.current = issues
    if (!worse) return
    setTip(TIPS[worse] ?? 'Check your form')
    clearTimeout(tipTimer.current)
    tipTimer.current = setTimeout(() => setTip(''), 2500)
  }

  async function start() {
    const mine = { stream: null, socket: null, paused: false, endAll: false, sendFrame: () => {} }
    session.current = mine
    seenIssues.current = {}
    setError(''); setSummary(null); setDone([]); setFrame(null); setSeconds(0); setPhase('starting')
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false })
    } catch (e) {
      stop()
      setError(`Could not open the camera (${e.name}). Allow camera access and close other camera apps.`)
      return
    }
    // the tab may have been closed while the browser was asking for permission
    if (session.current !== mine) return stream.getTracks().forEach((t) => t.stop())
    mine.stream = stream
    const video = videoRef.current
    video.srcObject = stream
    await video.play().catch(() => {})

    for (let n = 3; n > 0; n--) {
      if (session.current !== mine) return
      setCount(n)
      await new Promise((ok) => setTimeout(ok, 1000))
    }
    if (session.current !== mine) return
    setCount(0)

    const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${scheme}://${location.host}/ws/live?exercise=${exercise.current}`)
    mine.socket = socket
    const canvas = new OffscreenCanvas(640, 480) // much faster than canvas.toBlob in a background window

    // send the next frame only after the previous one was answered, so there is never a backlog
    mine.sendFrame = function sendFrame() {
      if (session.current !== mine || mine.paused || socket.readyState !== WebSocket.OPEN) return
      if (!video.videoWidth) return void setTimeout(sendFrame, 100)
      canvas.width = 640
      canvas.height = Math.round((640 * video.videoHeight) / video.videoWidth)
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
      canvas.convertToBlob({ type: 'image/jpeg', quality: 0.7 }).then((blob) => {
        if (session.current === mine && !mine.paused && socket.readyState === WebSocket.OPEN) socket.send(blob)
      })
    }

    socket.onopen = () => { setPhase('on'); mine.sendFrame() }
    socket.onmessage = (event) => {
      if (session.current !== mine) return
      const data = JSON.parse(event.data)
      if (data.type === 'frame') { setFrame(data); checkForm(data.issues); mine.sendFrame() }
      else if (data.type === 'summary') onSummary.current(data)
      else if (data.type === 'error') setError(data.message)
    }
    socket.onclose = () => {
      if (session.current === mine) { stop(); setError('Connection to the server was closed.') }
    }
  }

  const running = phase !== 'off'
  const live = (phase === 'on' || phase === 'saving') && frame
  const last = done.at(-1)
  const setLabel = sets ? `Set ${setNumber} of ${sets}` : `Set ${setNumber}`

  // while a workout runs, the camera, the numbers and the buttons fill the screen: no scrolling needed
  useEffect(() => {
    if (!running) return
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = '' }
  }, [running])

  return (
    <div>
      {!running && (
        <>
          <div className="plan">
            <NumberLimit label="Reps in one set" value={goal} onChange={setGoal} fallback={10} max={200} />
            <NumberLimit label="How many sets" value={sets} onChange={setSets} fallback={3} max={20} />
            <fieldset className="limit">
              <legend>Rest between sets</legend>
              <div className="seg" role="radiogroup" aria-label="Rest between sets">
                {[[0, 'Off'], [15, '15 s'], [30, '30 s'], [60, '60 s']].map(([v, name]) => (
                  <button key={v} type="button" role="radio" aria-checked={restSecs === v}
                          className={restSecs === v ? 'on' : ''} onClick={() => setRestSecs(v)}>{name}</button>
                ))}
              </div>
            </fieldset>
          </div>
          <p className="muted howend">
            {goal ? `A set ends by itself at ${goal} reps.` : 'No rep limit: press “Finish set” when you are done.'}{' '}
            {sets ? `The workout ends after ${sets} set${sets > 1 ? 's' : ''}.` : 'No set limit: press “End workout” to stop.'}
          </p>
        </>
      )}

      <div className={running ? 'workout' : ''} role={running ? 'dialog' : undefined} aria-label={running ? 'Live workout' : undefined}>
        <div className="controls">
          {!running && <button className="cta" onClick={start}>Start workout</button>}
          {phase === 'starting' && <button className="cta stop" onClick={stop}>Cancel</button>}
          {(phase === 'on' || phase === 'saving' || phase === 'rest') && (
            <>
              <button className="cta end" disabled={phase === 'saving'} onClick={endWorkout}>■ End workout</button>
              {phase !== 'rest' && (
                <>
                  <button disabled={phase !== 'on' || reps === 0} onClick={() => finishSet()}>Finish set</button>
                  <button disabled={phase !== 'on'} onClick={() => { send({ type: 'reset' }); setSeconds(0); seenIssues.current = {} }}>
                    Restart count
                  </button>
                </>
              )}
            </>
          )}
        </div>
        {error && <p className="error">{error}</p>}

        <div className="wstage">
          <div className={count ? 'stage countdown' : ''}>
            <video ref={videoRef} className="preview" muted playsInline />
            {count > 0 && <div className="big"><b key={count}>{count}</b></div>}
          </div>

          {phase === 'rest' && last && (
            <div className="rest">
              <small className="kicker">Rest · {sets ? `set ${done.length} of ${sets}` : `set ${done.length}`} done</small>
              <div className="timer">{rest}<em>sec</em></div>
              <div className="legend">
                <span className="ok">✓ {last.reps.filter((r) => r.kind === 'ok').length} clean</span>
                <span className="bad">⚠ {last.reps.filter((r) => r.kind === 'bad').length} form</span>
                <span className="half">½ {last.reps.filter((r) => r.kind === 'half').length} half</span>
              </div>
              <p className="says">{last.feedback}</p>
              {last.suggestions?.[0] && <p className="muted">💡 {last.suggestions[0]}</p>}
              {last.audio && <VoiceButton key={last.audio} audio={last.audio} />}
              <p className="muted">{setLabel.replace('Set', 'Next: set')} starts by itself.</p>
              <div className="controls">
                <button className="cta" onClick={nextSet}>Skip rest</button>
                <button onClick={() => setRest((r) => r + 15)}>+15 s</button>
              </div>
            </div>
          )}
          {live ? (
            <div className="stage live">
              <img alt="Live camera with pose" src={`data:image/jpeg;base64,${frame.image}`} />
              <div className="hud top">
                <span className="dot" />{setLabel} · {clock(seconds)} · {LABELS[frame.exercise] ?? 'Detecting…'}
              </div>
              <div className="hud counter" style={{ '--p': goal ? Math.min(100, (100 * reps) / goal) : 0 }}>
                <strong key={reps}>{reps}</strong><span>{goal ? `of ${goal}` : 'reps'}</span>
              </div>
              {tip && !reached && <div className="hud tip">⚠ {tip}</div>}
              {reached && <div className="hud done">Set complete!</div>}
              {phase === 'saving' && !reached && <div className="hud done">Saving…</div>}
              {frame.warning && <div className="hud warning">{frame.warning}</div>}
            </div>
          ) : !count && phase !== 'rest' && (
            <div className="stage empty">
              <Icon name="camera" size={46} />
              <strong>{running ? 'Starting camera…' : 'Your live coach is ready'}</strong>
              <small>Press start, then use the 3 seconds to step back until your whole body is visible.</small>
            </div>
          )}
        </div>
      </div>
      {summary && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Workout results">
          <div className="sheet">
            <SessionResult results={summary} goal={goal} sets={sets} />
            <div className="controls">
              <button className="cta" onClick={start}>New workout</button>
              <button onClick={onProgress}>See my progress</button>
              <button onClick={() => setSummary(null)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
