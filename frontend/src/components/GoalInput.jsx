export default function GoalInput({ label, value, onChange, max, step }) {
  const set = (n) => onChange(Math.min(max, Math.max(1, n)))
  return (
    <fieldset className="limit">
      <legend>{label}</legend>
      <div className="stepper">
        <button type="button" aria-label={`Less: ${label}`} onClick={() => set(value - step)}>−</button>
        <input type="number" min="1" max={max} aria-label={label} value={value}
               onChange={(e) => set(Number(e.target.value) || 1)} />
        <button type="button" aria-label={`More: ${label}`} onClick={() => set(value + step)}>+</button>
      </div>
    </fieldset>
  )
}
