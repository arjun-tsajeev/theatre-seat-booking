import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'
import { dayKey, formatDate, formatDuration, formatTime } from '../format.js'

export default function TheatreShowsPage() {
  const { theatreId } = useParams()
  const [theatre, setTheatre] = useState(null)
  const [shows, setShows] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.theatres().then((list) => setTheatre(list.find((t) => String(t.id) === theatreId)))
    api.theatreShows(theatreId).then(setShows).catch((e) => setError(e.message))
  }, [theatreId])

  // Group shows by calendar day
  const days = []
  for (const show of shows || []) {
    const last = days[days.length - 1]
    if (last && last.key === dayKey(show.start_time)) last.shows.push(show)
    else days.push({ key: dayKey(show.start_time), label: formatDate(show.start_time), shows: [show] })
  }

  return (
    <>
      <Link to="/" className="back">← All theatres</Link>
      <div className="page-head">
        <h1>{theatre?.name || 'Shows'}</h1>
        {theatre && <p className="muted">{theatre.location}</p>}
      </div>
      <Alert>{error}</Alert>
      {!shows && !error && <p className="muted">Loading shows…</p>}
      {shows?.length === 0 && (
        <div className="empty">
          <p>No upcoming shows here yet.</p>
          <Link to="/" className="btn">Choose another theatre</Link>
        </div>
      )}
      {days.map((day) => (
        <section key={day.key} className="day">
          <h2 className="day-title">{day.label}</h2>
          <div className="show-list">
            {day.shows.map((s) => {
              const soldOut = s.available_seats === 0
              return (
                <Link
                  to={`/shows/${s.id}`}
                  key={s.id}
                  className={`show-card ${soldOut ? 'is-soldout' : ''}`}
                >
                  <div className="show-time">{formatTime(s.start_time)}</div>
                  <div className="show-info">
                    <strong>{s.movie_name}</strong>
                    <span className="muted small">{formatDuration(s.duration_minutes)}</span>
                  </div>
                  <span className={`badge ${soldOut ? 'badge-grey' : s.available_seats < 15 ? 'badge-amber' : 'badge-green'}`}>
                    {soldOut ? 'Sold out' : `${s.available_seats} left`}
                  </span>
                </Link>
              )
            })}
          </div>
        </section>
      ))}
    </>
  )
}
