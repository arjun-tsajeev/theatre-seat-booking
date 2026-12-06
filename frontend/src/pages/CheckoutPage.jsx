import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'
import { formatDateTime } from '../format.js'
import { clearHold } from '../savedHold.js'

export default function CheckoutPage() {
  const { bookingId } = useParams()
  const navigate = useNavigate()
  const [booking, setBooking] = useState(null)
  const [deadline, setDeadline] = useState(null) // ms timestamp when the hold ends
  const [secondsLeft, setSecondsLeft] = useState(0)
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const applyBooking = (b) => {
    setBooking(b)
    // Use "seconds left" from the server instead of comparing clocks.
    if (b.status === 'HELD') {
      setSecondsLeft(b.expires_in_seconds)
      setDeadline(Date.now() + b.expires_in_seconds * 1000)
    }
  }

  useEffect(() => {
    api.getBooking(bookingId).then(applyBooking).catch((e) => setError(e.message))
  }, [bookingId])

  // Countdown timer
  useEffect(() => {
    if (!deadline) return
    const tick = () => setSecondsLeft(Math.max(0, Math.round((deadline - Date.now()) / 1000)))
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [deadline])

  const expired = booking?.status === 'EXPIRED' || (booking?.status === 'HELD' && deadline && secondsLeft === 0)

  const confirm = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const b = await api.confirm(bookingId, name, phone)
      clearHold(b.show_id) // confirmed: going back must not try to release these seats
      setBooking(b)
    } catch (err) {
      if (err.status === 410) setBooking((b) => ({ ...b, status: 'EXPIRED' }))
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const changeSeats = async () => {
    setBusy(true)
    try {
      await api.releaseHold(bookingId)
    } catch {
      // Even if this fails the hold expires on its own in a few minutes.
    }
    navigate(`/shows/${booking.show_id}`)
  }

  if (!booking) return error ? <Alert>{error}</Alert> : <p className="muted">Loading…</p>

  const summary = (
    <div className="ticket">
      <div>
        <div className="ticket-movie">{booking.movie_name}</div>
        <div className="muted">{booking.theatre_name}</div>
        <div className="muted">{formatDateTime(booking.start_time)}</div>
      </div>
      <div className="ticket-seats">
        <span className="small muted">Seats</span>
        <strong>{booking.seats.join(', ')}</strong>
      </div>
    </div>
  )

  if (booking.status === 'CONFIRMED') {
    return (
      <div className="narrow">
        <div className="card success-card">
          <div className="success-icon">✓</div>
          <h1>Booking confirmed</h1>
          <p className="muted">
            Reference <strong className="ref">{booking.reference}</strong>
          </p>
          {summary}
          <p className="small muted">
            Booked for {booking.customer_name} · {booking.phone}. Use this phone number to find or cancel the booking.
          </p>
          <div className="actions">
            <Link to={`/my-bookings?phone=${encodeURIComponent(booking.phone)}`} className="btn btn-primary">
              View my bookings
            </Link>
            <Link to="/" className="btn">Book more</Link>
          </div>
        </div>
      </div>
    )
  }

  if (expired || booking.status === 'CANCELLED') {
    return (
      <div className="narrow">
        <div className="card">
          <h1>{expired ? 'Your hold expired' : 'Hold released'}</h1>
          <p className="muted">
            {expired
              ? 'Seats are held for 5 minutes. The time ran out, so these seats were released for others.'
              : 'These seats were released.'}
          </p>
          {summary}
          <div className="actions">
            <Link to={`/shows/${booking.show_id}`} className="btn btn-primary">Select seats again</Link>
          </div>
        </div>
      </div>
    )
  }

  const mm = String(Math.floor(secondsLeft / 60))
  const ss = String(secondsLeft % 60).padStart(2, '0')

  return (
    <div className="narrow">
      <div className="card">
        <div className="checkout-head">
          <h1>Checkout</h1>
          <div className={`timer ${secondsLeft <= 60 ? 'timer-urgent' : ''}`} aria-live="polite">
            Seats held for <strong>{mm}:{ss}</strong>
          </div>
        </div>
        {summary}
        <Alert>{error}</Alert>
        <form onSubmit={confirm} className="form">
          <label>
            Your name
            <input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={100} autoFocus />
          </label>
          <label>
            Phone number
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
              inputMode="tel"
              placeholder="e.g. 98765 43210"
            />
            <span className="hint">You'll use this to look up or cancel your booking.</span>
          </label>
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? 'Confirming…' : 'Confirm booking'}
            </button>
            <button type="button" className="btn" onClick={changeSeats} disabled={busy}>
              Change seats
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
