import { useState } from 'react'
import { api } from '../lib/api.js'

export default function AuthDialog({ startName, onDone, onClose }) {
  const [mode, setMode] = useState('create')
  const [name, setName] = useState(startName === 'Guest' ? '' : startName)
  const [pin, setPin] = useState('')
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setError('')
    try {
      onDone(await api(`/api/profile/${mode}`, { method: 'POST', body: { name, pin } }))
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Profile">
      <form className="sheet auth" onSubmit={submit}>
        <h2>{mode === 'create' ? 'Create your profile' : 'Welcome back'}</h2>
        <div className="switch">
          <button type="button" className={mode === 'create' ? 'active' : ''} onClick={() => { setMode('create'); setError('') }}>New profile</button>
          <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => { setMode('login'); setError('') }}>Log in</button>
        </div>
        <label>Name<input autoFocus value={name} maxLength={40} onChange={(e) => setName(e.target.value)} /></label>
        <label>
          PIN (4 to 8 digits)
          <input type="password" inputMode="numeric" value={pin} maxLength={8}
                 onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} />
        </label>
        {error && <p className="error">{error}</p>}
        <button className="cta" type="submit" disabled={name.trim().length < 2 || pin.length < 4}>
          {mode === 'create' ? 'Create profile' : 'Log in'}
        </button>
        <button type="button" onClick={onClose}>Continue without profile</button>
        <small>Your profile is stored only on this computer.</small>
      </form>
    </div>
  )
}
