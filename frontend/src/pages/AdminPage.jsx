import { useEffect, useState } from 'react'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'
import { formatDateTime, formatDuration } from '../format.js'

const emptyForm = { theatre_id: '', movie_name: '', date: '', time: '', duration_minutes: 150 }

export default function AdminPage() {
  const [theatres, setTheatres] = useState([])
  const [shows, setShows] = useState(null)
  const [form, setForm] = useState(emptyForm)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)

  const loadShows = () => api.allShows().then(setShows).catch((e) => setError(e.message))

  useEffect(() => {
    api.theatres().then(setTheatres).catch((e) => setError(e.message))
    loadShows()
  }, [])

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    // The admin types a local date and time; we send it to the API as UTC.
    const start = new Date(`${form.date}T${form.time}`)
    if (Number.isNaN(start.getTime())) {
      setError('Please enter a valid date and time.')
      return
    }
    setSaving(true)
    try {
      const show = await api.createShow({
        theatre_id: Number(form.theatre_id),
        movie_name: form.movie_name,
        start_time: start.toISOString(),
        duration_minutes: Number(form.duration_minutes),
      })
      setMessage(`Created "${show.movie_name}" at ${show.theatre_name} on ${formatDateTime(show.start_time)}.`)
      setForm({ ...emptyForm, theatre_id: form.theatre_id })
      loadShows()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const today = new Date().toLocaleDateString('en-CA') // YYYY-MM-DD in local time

  return (
    <>
      <div className="page-head">
        <h1>Admin · Shows</h1>
        <p className="muted">Create shows for a theatre. Each theatre has one screen, so shows can't overlap.</p>
      </div>

      <div className="admin-grid">
        <form className="card form" onSubmit={submit}>
          <h2>New show</h2>
          <Alert onClose={() => setError('')}>{error}</Alert>
          <Alert kind="success" onClose={() => setMessage('')}>{message}</Alert>
          <label>
            Theatre
            <select value={form.theatre_id} onChange={set('theatre_id')} required>
              <option value="">Choose a theatre…</option>
              {theatres.map((t) => (
                <option key={t.id} value={t.id}>{t.name} ({t.total_seats} seats)</option>
              ))}
            </select>
          </label>
          <label>
            Movie name
            <input value={form.movie_name} onChange={set('movie_name')} required maxLength={200} />
          </label>
          <div className="form-row">
            <label>
              Date
              <input type="date" value={form.date} min={today} onChange={set('date')} required />
            </label>
            <label>
              Start time
              <input type="time" value={form.time} onChange={set('time')} required />
            </label>
          </div>
          <label>
            Duration (minutes)
            <input type="number" min={30} max={400} value={form.duration_minutes} onChange={set('duration_minutes')} required />
          </label>
          <button className="btn btn-primary" disabled={saving}>
            {saving ? 'Creating…' : 'Create show'}
          </button>
        </form>

        <div className="card">
          <h2>Upcoming shows</h2>
          {!shows && <p className="muted">Loading…</p>}
          {shows?.length === 0 && <p className="muted">No upcoming shows.</p>}
          {shows?.length > 0 && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Theatre</th>
                    <th>Movie</th>
                    <th>Taken</th>
                  </tr>
                </thead>
                <tbody>
                  {shows.map((s) => (
                    <tr key={s.id}>
                      <td>{formatDateTime(s.start_time)}</td>
                      <td>{s.theatre_name}</td>
                      <td>
                        {s.movie_name}
                        <div className="small muted">{formatDuration(s.duration_minutes)}</div>
                      </td>
                      <td>{s.total_seats - s.available_seats} / {s.total_seats}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
