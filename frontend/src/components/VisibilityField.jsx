// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { VISIBILITY_OPTIONS } from '../api.js'

// Public or Private, as two radio buttons with a line explaining each.
export default function VisibilityField({ value, onChange, error }) {
  return (
    <fieldset
      className="visibility-field"
      aria-describedby={error ? 'visibility-error' : undefined}
    >
      <legend>Visibility</legend>
      {VISIBILITY_OPTIONS.map((option) => (
        <label key={option.value} className="radio-option">
          <input
            type="radio"
            name="visibility"
            value={option.value}
            checked={value === option.value}
            onChange={() => onChange(option.value)}
          />
          <span>
            {option.label}
            <span className="radio-hint">{option.hint}</span>
          </span>
        </label>
      ))}
      {error && (
        <p id="visibility-error" className="field-error">
          {error}
        </p>
      )}
    </fieldset>
  )
}
