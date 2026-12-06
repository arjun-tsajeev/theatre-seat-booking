import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'

export default function TheatresPage() {
  const [theatres, setTheatres] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.theatres().then(setTheatres).catch((e) => setError(e.message))
  }, [])

  return (
    <>
      <div className="page-head">
        <h1>Choose a theatre</h1>
        <p className="muted">Pick a theatre to see its upcoming shows.</p>
      </div>
      <Alert>{error}</Alert>
      {!theatres && !error && <p className="muted">Loading theatres…</p>}
      <div className="card-grid">
        {theatres?.map((t) => (
          <Link to={`/theatres/${t.id}`} key={t.id} className="card card-link">
            <div className="card-icon">🎭</div>
            <h3>{t.name}</h3>
            <p className="muted">{t.location}</p>
            <p className="small">{t.total_seats} seats · 1 screen</p>
            <span className="card-cta">See shows →</span>
          </Link>
        ))}
      </div>
    </>
  )
}
