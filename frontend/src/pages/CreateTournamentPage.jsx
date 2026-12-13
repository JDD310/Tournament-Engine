// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-7 (PR #10), TE-12 (PR #18). Every commit to it is
// co-authored by Claude. See "AI Assistance" in README.md.

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createTournament, FORMAT_LABELS } from '../api.js'
import TextField from '../components/TextField.jsx'
import VisibilityField from '../components/VisibilityField.jsx'
import { DEFAULT_SWISS_THRESHOLD, validateTournament } from '../validation.js'

// What the API gets: the Swiss thresholds only for a Swiss tournament.
function toPayload({ name, game, format, visibility, wins_to_advance, losses_to_eliminate }) {
  const payload = { name, game, format, visibility }
  if (format === 'swiss') {
    payload.wins_to_advance = Number(String(wins_to_advance).trim())
    payload.losses_to_eliminate = Number(String(losses_to_eliminate).trim())
  }
  return payload
}

export default function CreateTournamentPage() {
  const navigate = useNavigate()
  const [fields, setFields] = useState({
    name: '',
    game: '',
    format: 'single_elimination',
    visibility: 'private',
    wins_to_advance: String(DEFAULT_SWISS_THRESHOLD),
    losses_to_eliminate: String(DEFAULT_SWISS_THRESHOLD),
  })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const setField = (key) => (value) => setFields((prev) => ({ ...prev, [key]: value }))

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)
    const clientErrors = validateTournament(fields)
    setErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSubmitting(true)
    try {
      const created = await createTournament(toPayload(fields))
      navigate(created.admin_path, { state: { justCreated: true } })
    } catch (err) {
      setErrors(err.fieldErrors ?? {})
      setFormError(err.message)
      setSubmitting(false)
    }
  }

  return (
    <main>
      <h1>Create a tournament</h1>
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          id="name"
          label="Tournament name"
          value={fields.name}
          onChange={setField('name')}
          error={errors.name}
        />
        <TextField
          id="game"
          label="Game"
          value={fields.game}
          onChange={setField('game')}
          error={errors.game}
        />
        <div className="field">
          <label htmlFor="format">Format</label>
          <select
            id="format"
            name="format"
            value={fields.format}
            onChange={(e) => setField('format')(e.target.value)}
            aria-invalid={errors.format ? 'true' : 'false'}
            aria-describedby={errors.format ? 'format-error' : undefined}
          >
            {Object.entries(FORMAT_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {errors.format && (
            <p id="format-error" className="field-error">
              {errors.format}
            </p>
          )}
        </div>
        {fields.format === 'swiss' && (
          <fieldset className="swiss-thresholds">
            <legend>Swiss stage</legend>
            <p className="muted">
              Teams play a round at a time against teams with the same record, and stop once they
              reach either number.
            </p>
            <TextField
              id="wins_to_advance"
              label="Wins to advance"
              type="number"
              inputMode="numeric"
              value={fields.wins_to_advance}
              onChange={setField('wins_to_advance')}
              error={errors.wins_to_advance}
            />
            <TextField
              id="losses_to_eliminate"
              label="Losses to eliminate"
              type="number"
              inputMode="numeric"
              value={fields.losses_to_eliminate}
              onChange={setField('losses_to_eliminate')}
              error={errors.losses_to_eliminate}
            />
          </fieldset>
        )}
        <VisibilityField
          value={fields.visibility}
          onChange={setField('visibility')}
          error={errors.visibility}
        />
        {formError && (
          <p role="alert" className="form-error">
            {formError}
          </p>
        )}
        <button type="submit" disabled={submitting}>
          {submitting ? 'Creating...' : 'Create tournament'}
        </button>
      </form>
    </main>
  )
}
