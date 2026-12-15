import { useEffect, useState } from 'react'

// A number the user chooses freely, or "No limit" (value 0).
export default function NumberLimit({ label, value, onChange, fallback, max, disabled }) {
  const [text, setText] = useState(String(value || fallback))
  useEffect(() => { if (value) setText(String(value)) }, [value])
  const set = (n) => onChange(Math.min(max, Math.max(1, Math.round(n) || 1)))

  return (
    <fieldset className="limit" disabled={disabled}>
      <legend>{label}</legend>
      <div className="stepper">
        <button type="button" aria-label={`Less: ${label}`} disabled={!value} onClick={() => set(value - 1)}>−</button>
        <input type="number" min="1" max={max} aria-label={label} disabled={!value}
               value={value ? text : ''} placeholder="∞"
               onChange={(e) => { setText(e.target.value); if (Number(e.target.value) >= 1) set(Number(e.target.value)) }}
               onBlur={() => value && setText(String(value))} />
        <button type="button" aria-label={`More: ${label}`} disabled={!value} onClick={() => set(value + 1)}>+</button>
      </div>
      <label className="nolimit">
        <input type="checkbox" checked={!value} onChange={(e) => onChange(e.target.checked ? 0 : Number(text) || fallback)} />
        No limit
      </label>
    </fieldset>
  )
}
