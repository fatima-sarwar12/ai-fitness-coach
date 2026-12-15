import { useEffect, useRef, useState } from 'react'
import Summary from '../components/Summary.jsx'
import Icon from '../lib/icons.jsx'
import { LABELS } from '../lib/labels.js'

// fetch cannot report upload progress, so the video is sent with XMLHttpRequest
function upload(body, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/analyze')
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
    xhr.onerror = () => reject(new Error('Could not reach the server. Is it running?'))
    xhr.onload = () => {
      let data = {}
      try { data = JSON.parse(xhr.responseText) } catch { /* not JSON */ }
      xhr.status < 300 ? resolve(data) : reject(new Error(data.detail || 'Upload failed'))
    }
    xhr.send(body)
  })
}

const STEPS = ['Upload', 'Analyze', 'Result']
const mb = (bytes) => `${(bytes / 1048576).toFixed(1)} MB`

export default function UploadPanel({ settings }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [length, setLength] = useState(0)
  const [stage, setStage] = useState('idle') // idle -> uploading -> analyzing -> done
  const [sent, setSent] = useState(0)        // 0..1 of the video that reached the server
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const quick = true  // read every 2nd frame: about twice as fast (no switch on the page; set false for every frame)
  const alive = useRef(true)
  const view = useRef(null)
  const picker = useRef(null)
  const busy = stage === 'uploading' || stage === 'analyzing'
  const showing = busy || Boolean(job?.frame)

  useEffect(() => {
    alive.current = true
    return () => { alive.current = false } // stop polling when the tab is closed
  }, [])

  // a small picture of the chosen video, so the user can see that the right file was picked
  useEffect(() => {
    if (!file) return setPreview('')
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  // bring the progress and the video into view as soon as the work starts
  useEffect(() => { if (showing) view.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [showing])

  function choose(chosen) {
    if (!chosen || busy) return
    setFile(chosen); setJob(null); setError(''); setStage('idle'); setSent(0); setLength(0)
  }

  async function analyze() {
    setStage('uploading'); setSent(0); setError(''); setJob(null)
    const body = new FormData()
    body.append('file', file)
    body.append('exercise', settings.exercise)
    body.append('user', settings.user)
    body.append('use_llm', settings.useLlm)
    body.append('voice', settings.voice)
    body.append('token', settings.token)
    body.append('quick', quick)
    try {
      const { job_id } = await upload(body, (p) => alive.current && setSent(p))
      if (alive.current) { setSent(1); setStage('analyzing') }
      while (alive.current) {
        const r = await fetch(`/api/jobs/${job_id}`)
        if (!r.ok) throw new Error('The analysis was lost. Please try again.')
        const state = await r.json()
        if (!alive.current) break
        setJob(state)
        if (state.done) { if (state.error) throw new Error(state.error); setStage('done'); break }
        await new Promise((ok) => setTimeout(ok, 120))
      }
    } catch (e) {
      if (alive.current) { setError(e.message); setStage('idle') }
    }
  }

  const step = { idle: file ? 0 : -1, uploading: 0, analyzing: 1, done: 3 }[stage]
  const percent = Math.round((stage === 'uploading' ? sent : job?.progress ?? 0) * 100)

  return (
    <div>
      <label className={`drop ${over ? 'over' : ''} ${file ? 'picked' : ''}`}
             onDrop={(e) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]) }}
             onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}>
        <input ref={picker} type="file" accept="video/*,.mkv" disabled={busy}
               onChange={(e) => { choose(e.target.files[0]); e.target.value = '' }} />
        {file ? (
          <>
            <video src={preview} muted playsInline preload="metadata" aria-hidden="true"
                   onLoadedMetadata={(e) => setLength(e.target.duration)} />
            <div className="filecard">
              <span className="ready">✓ Video selected</span>
              <strong>{file.name}</strong>
              <small>{mb(file.size)}{length ? ` · ${Math.round(length)} sec` : ''}{busy ? '' : ' · click to change'}</small>
            </div>
          </>
        ) : (
          <>
            <Icon name="upload" size={34} />
            <strong>Drop your workout video here</strong>
            <small>or click to browse · MP4, MOV, AVI, MKV up to 200 MB</small>
          </>
        )}
      </label>

      <div className="uprow">
        <button className="cta" disabled={!file || busy} onClick={analyze}>
          {stage === 'uploading' ? `Uploading… ${percent}%` : stage === 'analyzing' ? `Analyzing… ${percent}%` : stage === 'done' ? 'Analyze again' : 'Analyze my workout'}
        </button>
        {file && !busy && (
          <button type="button" className="another" onClick={() => picker.current?.click()}>
            <Icon name="upload" size={18} /> Upload another video
          </button>
        )}
      </div>
      {error && <p className="error">{error}</p>}

      {step >= 0 && (
        <ol className="steps3" aria-label="Progress">
          {STEPS.map((name, i) => (
            <li key={name} className={i < step ? 'done' : i === step ? 'now' : ''}>
              <b>{i < step ? '✓' : i + 1}</b>{name}
            </li>
          ))}
        </ol>
      )}

      {(busy || job?.frame || job?.result) && (
        <div className="analysis" ref={view}>
          {job?.frame ? (
            <figure className={`player ${stage === 'analyzing' ? 'scanning' : ''}`}>
              <img alt="Your video with body points" src={`data:image/jpeg;base64,${job.frame}`} />
              <figcaption><i style={{ width: `${Math.round((job.progress ?? 0) * 100)}%` }} /></figcaption>
            </figure>
          ) : null}
          {job?.result ? <Summary result={job.result} /> : (
            <aside className="livecard">
              {stage === 'uploading' ? (
                <>
                  <small><span className="dot" />Step 1 of 2</small>
                  <h3>Uploading your video</h3>
                  <strong key="up">{percent}<em>%</em></strong>
                  <span>{file ? mb(file.size * sent) : ''} of {file ? mb(file.size) : ''} sent</span>
                </>
              ) : (
                <>
                  <small><span className="dot" />Step 2 of 2 · Analyzing</small>
                  <h3>{LABELS[job?.live?.exercise] ?? 'Finding the exercise…'}</h3>
                  <strong key={job?.live?.reps}>{job?.live?.reps ?? 0}</strong>
                  <span>reps counted</span>
                </>
              )}
              <div className="bar"><i style={{ width: `${percent}%` }} /></div>
              <span>{stage === 'uploading' ? 'The video is sent to the app on this laptop.' : `${percent}% of the video checked`}</span>
            </aside>
          )}
        </div>
      )}
    </div>
  )
}
