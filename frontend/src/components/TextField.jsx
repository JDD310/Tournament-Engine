// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-7 (PR #10). Every commit to it is co-authored by Claude.
// See "AI Assistance" in README.md.

// type and inputMode are passed to the input (e.g. 'number' and 'numeric').
export default function TextField({ id, label, value, onChange, error, type, inputMode }) {
  const errorId = `${id}-error`
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name={id}
        type={type}
        inputMode={inputMode}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={error ? errorId : undefined}
      />
      {error && (
        <p id={errorId} className="field-error">
          {error}
        </p>
      )}
    </div>
  )
}
