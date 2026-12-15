import { useEffect, useRef, useState } from 'react'

// the signed-in chip in the header, with a small menu under it
export default function AccountMenu({ name, onProfile, onSignOut }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)

  useEffect(() => {
    if (!open) return
    const outside = (e) => { if (!box.current.contains(e.target)) setOpen(false) }
    const escape = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape) }
  }, [open])

  const pick = (action) => () => { setOpen(false); action() }

  return (
    <div className="account" ref={box}>
      <button className="who me" onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="true"
              aria-label={`Account of ${name}`} title={name}>
        <span className="avatar">{(name.trim()[0] || 'G').toUpperCase()}</span>
        <span className="chev" aria-hidden="true" />
      </button>
      {open && (
        <div className="menu">
          <button onClick={pick(onProfile)}>My profile</button>
          <button className="out" onClick={pick(onSignOut)}>Sign out</button>
        </div>
      )}
    </div>
  )
}
