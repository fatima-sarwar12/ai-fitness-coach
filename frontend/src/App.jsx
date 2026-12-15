import { useEffect, useState } from 'react'
import UploadPanel from './pages/UploadPanel.jsx'
import WebcamPanel from './pages/WebcamPanel.jsx'
import HistoryPanel from './pages/HistoryPanel.jsx'
import ProfilePanel from './pages/ProfilePanel.jsx'
import AuthDialog from './components/AuthDialog.jsx'
import Features from './components/Features.jsx'
import Hero from './components/Hero.jsx'
import ChatWidget from './components/ChatWidget.jsx'
import AccountMenu from './components/AccountMenu.jsx'
import Icon from './lib/icons.jsx'
import { api } from './lib/api.js'
import { initialTheme, applyTheme } from './lib/theme.js'
import { LABELS, HINTS } from './lib/labels.js'

const TABS = [['upload', 'Upload', 'upload'], ['live', 'Live coach', 'camera'], ['history', 'Progress', 'chart']]
const TOKEN = 'fitcoach-token'

export default function App() {
  const [config, setConfig] = useState(null)
  const [offline, setOffline] = useState(false)
  const [tab, setTab] = useState('upload')
  const [auth, setAuth] = useState(false) // is the create / log in window open?
  const [welcome, setWelcome] = useState('')
  const [theme, setTheme] = useState(initialTheme)
  useEffect(() => applyTheme(theme), [theme])
  const [scrolled, setScrolled] = useState(false) // the header gets a shadow once the page moves
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])
  // token is empty for a guest; voice stays off until the user turns it on
  const [settings, setSettings] = useState({ user: 'Guest', token: '', exercise: 'squat', useLlm: false, voice: false })
  const set = (key, value) => setSettings((s) => ({ ...s, [key]: value }))

  useEffect(() => {
    api('/api/config')
      .then((c) => {
        setConfig(c)
        setSettings((s) => ({ ...s, exercise: c.auto ? 'auto' : c.exercises[0], useLlm: c.llm }))
      })
      .catch(() => setOffline(true))
    const token = localStorage.getItem(TOKEN) // stay logged in after a refresh
    if (token) {
      api('/api/profile', { token })
        .then((d) => setSettings((s) => ({ ...s, token, user: d.name })))
        .catch(() => localStorage.removeItem(TOKEN))
    }
  }, [])

  function loggedIn({ token, name, moved }) {
    localStorage.setItem(TOKEN, token)
    setSettings((s) => ({ ...s, token, user: name }))
    setWelcome(moved ? `${moved} earlier workout(s) under “${name}” were moved into your profile.` : '')
    setAuth(false)
    setTab('profile')
  }

  function loggedOut() {
    localStorage.removeItem(TOKEN)
    setSettings((s) => ({ ...s, token: '', user: 'Guest' }))
    setWelcome('')
    setTab('upload')
  }

  async function signOut() {
    await api('/api/profile/logout', { method: 'POST', token: settings.token }).catch(() => {})
    loggedOut()
  }

  // a tab in the header opens its section and scrolls straight to it
  function openTab(id) {
    if (id === 'upload' || id === 'live') return goTo(id)
    setTab(id)
    requestAnimationFrame(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
  }
  // the hero buttons open a tab and bring the exercise cards into view
  function goTo(id) {
    setTab(id)
    requestAnimationFrame(() => document.querySelector('.hero + h2')?.scrollIntoView({ behavior: 'smooth' }))
  }

  if (offline) return <p className="notice">The Python server is not running. Start it and reload this page.</p>
  if (!config) return <p className="notice">Warming up…</p>

  const options = config.auto ? ['auto', ...config.exercises] : config.exercises
  const tabs = settings.token ? [...TABS, ['profile', 'My profile', 'bolt']] : TABS
  const training = tab === 'upload' || tab === 'live'

  return (
    <>
      <header className={`topbar ${scrolled ? 'scrolled' : ''}`}>
        <div className="barinner">
          <button className="brand" onClick={() => { setTab('upload'); window.scrollTo({ top: 0, behavior: 'smooth' }) }}
                  aria-label="AI Fit Coach, go to top">
            <span className="logo"><Icon name="bolt" /></span>
            <span className="brandtext"><span>AI <em>FIT</em>COACH</span><small>Move better, every rep</small></span>
          </button>
          <nav>
            {tabs.map(([id, name, icon]) => (
              <button key={id} className={tab === id ? 'active' : ''} aria-label={name} title={name} onClick={() => openTab(id)}>
                <Icon name={icon} size={18} /><span>{name}</span>
              </button>
            ))}
          </nav>
          <div className="actions">
            <button className={`voicebtn ${settings.voice ? 'on' : ''}`} aria-pressed={settings.voice}
                    title={settings.voice ? 'Voice coach is on: the coach reads your feedback aloud. Click to turn off.' : 'Voice coach is off. Click to have the coach read your feedback aloud.'}
                    onClick={() => set('voice', !settings.voice)}>
              <Icon name={settings.voice ? 'volume' : 'mute'} size={18} />
              <span>Voice</span>
            </button>
            {settings.token ? (
              <AccountMenu name={settings.user} onProfile={() => setTab('profile')} onSignOut={signOut} />
            ) : (
              <div className="who">
                <span className="avatar">{(settings.user.trim()[0] || 'G').toUpperCase()}</span>
                <label className="whotext">
                  <input aria-label="Your name" value={settings.user} maxLength={40} onChange={(e) => set('user', e.target.value)} onFocus={(e) => e.target.select()} />
                </label>
                <button className="join" onClick={() => setAuth(true)}>Sign up</button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main>
        {training && (
          <>
            <Hero onLive={() => goTo('live')} onUpload={() => goTo('upload')} />

            <h2>Pick your move</h2>
            <div className="moves" role="radiogroup" aria-label="Exercise">
              {options.map((o) => (
                <button key={o} role="radio" aria-checked={settings.exercise === o}
                        className={`move ${o} ${settings.exercise === o ? 'active' : ''}`} onClick={() => set('exercise', o)}>
                  <span className="badge"><Icon name={o} size={30} /></span>
                  <strong>{LABELS[o]}</strong>
                  <small>{HINTS[o]}</small>
                </button>
              ))}
            </div>
          </>
        )}

        {tab === 'upload' && <UploadPanel settings={settings} />}
        {tab === 'live' && <WebcamPanel settings={settings} onProgress={() => setTab('history')} />}
        {tab === 'history' && <HistoryPanel user={settings.user} token={settings.token} />}
        {tab === 'profile' && (
          <>
            {welcome && <p className="notice small">{welcome}</p>}
            <ProfilePanel token={settings.token} onLogout={loggedOut} onTrain={(exercise) => { if (exercise) set('exercise', exercise); goTo('live') }} />
          </>
        )}

        {training && <Features loggedIn={Boolean(settings.token)} onCreate={() => setAuth(true)}
                             onPick={(id) => { set('exercise', id); setTab('live'); requestAnimationFrame(() => document.querySelector('.moves')?.scrollIntoView({ block: 'center' })) }} />}
      </main>
      <button className={`voicefab ${settings.voice ? 'on' : ''}`} aria-pressed={settings.voice}
              aria-label={settings.voice ? 'Voice coach is on. Click to turn off.' : 'Voice coach is off. Click to turn on.'}
              title={settings.voice ? 'Voice on' : 'Voice off'} onClick={() => set('voice', !settings.voice)}>
        <Icon name={settings.voice ? 'volume' : 'mute'} size={20} />
      </button>
      <button className="themefab"onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}>
        <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} />
      </button>      <ChatWidget key={settings.token} token={settings.token} online={config.llm} />
      {auth && <AuthDialog startName={settings.user} onDone={loggedIn} onClose={() => setAuth(false)} />}
    </>
  )
}
