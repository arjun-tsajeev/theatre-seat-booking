import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'
import SeatMap from '../components/SeatMap.jsx'
import { formatDateTime, plural } from '../format.js'
import { saveHold, takeHold } from '../savedHold.js'

const MAX_SEATS = 10
const REFRESH_MS = 5000 // re-read the seat map so other users' bookings show up

export default function SeatSelectionPage() {
  const { showId } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState(new Map()) // seat id -> seat
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const selectedRef = useRef(selected)
  selectedRef.current = selected

  const load = useCallback(async () => {
    try {
      const map = await api.seatMap(showId)
      setData(map)
      // Drop selected seats that someone else has taken in the meantime.
      const available = new Set(map.seats.filter((s) => s.status === 'available').map((s) => s.id))
      const lost = [...selectedRef.current.values()].filter((s) => !available.has(s.id))
      if (lost.length) {
        setSelected((prev) => {
          const next = new Map(prev)
          lost.forEach((s) => next.delete(s.id))
          return next
        })
        const labels = lost.map((s) => `${s.row}${s.number}`).join(', ')
        setNotice(`${labels} ${lost.length === 1 ? 'was' : 'were'} just taken by someone else and removed from your selection.`)
      }
      return map
    } catch (e) {
      setError(e.message)
    }
  }, [showId])

  useEffect(() => {
    const start = async () => {
      // Coming back from checkout? Release our own hold first, so those seats are
      // available again, then pre-select them so the user can just edit the selection.
      const saved = takeHold(showId)
      if (saved) {
        try {
          await api.releaseHold(saved.bookingId)
        } catch {
          // 409 = already confirmed; anything else: the hold expires by itself
        }
      }
      const map = await load()
      if (saved && map) {
        const mine = map.seats.filter((s) => saved.seatIds.includes(s.id) && s.status === 'available')
        setSelected(new Map(mine.map((s) => [s.id, s])))
      }
    }
    start()
    const timer = setInterval(load, REFRESH_MS)
    return () => clearInterval(timer)
  }, [load, showId])

  const toggle = (seat) => {
    setError('')
    const next = new Map(selected)
    if (next.has(seat.id)) {
      next.delete(seat.id)
    } else if (next.size >= MAX_SEATS) {
      setError(`You can book up to ${MAX_SEATS} seats at a time.`)
      return
    } else {
      next.set(seat.id, seat)
    }
    setSelected(next)
  }

  const proceed = async () => {
    setSubmitting(true)
    setError('')
    setNotice('')
    try {
      const seatIds = [...selected.keys()]
      const hold = await api.createHold(Number(showId), seatIds)
      saveHold(showId, hold.id, seatIds)
      navigate(`/checkout/${hold.id}`)
    } catch (e) {
      setError(e.message)
      await load() // show the latest seat map; taken seats get deselected
      setNotice('') // the error above already explains what happened
      setSubmitting(false)
    }
  }

  if (!data) {
    return error ? <Alert>{error}</Alert> : <p className="muted">Loading seats…</p>
  }

  const { show, seats } = data
  const chosen = [...selected.values()].sort((a, b) => a.row.localeCompare(b.row) || a.number - b.number)

  return (
    <>
      <Link to={`/theatres/${show.theatre_id}`} className="back">← {show.theatre_name}</Link>
      <div className="page-head">
        <h1>{show.movie_name}</h1>
        <p className="muted">
          {show.theatre_name} · {formatDateTime(show.start_time)} · {show.available_seats} of {show.total_seats} seats available
        </p>
      </div>

      {show.has_started ? (
        <Alert>This show has already started. Booking is closed.</Alert>
      ) : show.available_seats === 0 ? (
        <Alert kind="info">This show is sold out. Seats may free up if someone cancels.</Alert>
      ) : null}
      <Alert kind="warning" onClose={() => setNotice('')}>{notice}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>

      <div className="card">
        <SeatMap seats={seats} selectedIds={selected} onToggle={toggle} />
      </div>

      <div className="summary-bar">
        <div>
          {chosen.length ? (
            <>
              <strong>{plural(chosen.length, 'seat')}</strong>
              <span className="muted"> · {chosen.map((s) => `${s.row}${s.number}`).join(', ')}</span>
            </>
          ) : (
            <span className="muted">Select up to {MAX_SEATS} seats</span>
          )}
        </div>
        <button
          className="btn btn-primary"
          disabled={!chosen.length || submitting || show.has_started}
          onClick={proceed}
        >
          {submitting ? 'Holding seats…' : 'Continue'}
        </button>
      </div>
    </>
  )
}
