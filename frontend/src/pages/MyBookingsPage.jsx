import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import Alert from '../components/Alert.jsx'
import { formatDateTime } from '../format.js'

export default function MyBookingsPage() {
  const [params, setParams] = useSearchParams()
  const [phone, setPhone] = useState(params.get('phone') || '')
  const [searchedPhone, setSearchedPhone] = useState('') // the number the list belongs to
  const [bookings, setBookings] = useState(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [cancellingId, setCancellingId] = useState(null)

  const search = async (value) => {
    setError('')
    setMessage('')
    try {
      setBookings(await api.findBookings(value))
      setSearchedPhone(value)
      setParams({ phone: value }, { replace: true })
    } catch (e) {
      setBookings(null)
      setError(e.message)
    }
  }

  // Coming from the confirmation page with ?phone=... searches straight away.
  useEffect(() => {
    if (params.get('phone')) search(params.get('phone'))
  }, [])

  const cancel = async (b) => {
    if (!window.confirm(`Cancel booking ${b.reference} for seats ${b.seats.join(', ')}? This can't be undone.`)) return
    setCancellingId(b.id)
    setError('')
    setMessage('')
    try {
      const updated = await api.cancel(b.id, searchedPhone)
      setBookings((list) => list.map((x) => (x.id === updated.id ? updated : x)))
      setMessage(`Booking ${updated.reference} was cancelled. Seats ${updated.seats.join(', ')} are available again.`)
    } catch (e) {
      setError(e.message)
    } finally {
      setCancellingId(null)
    }
  }

  return (
    <div className="narrow">
      <div className="page-head">
        <h1>My bookings</h1>
        <p className="muted">Enter the phone number you used when booking.</p>
      </div>

      <form
        className="search-row"
        onSubmit={(e) => {
          e.preventDefault()
          search(phone)
        }}
      >
        <input
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="Phone number"
          inputMode="tel"
          required
          aria-label="Phone number"
        />
        <button className="btn btn-primary">Find bookings</button>
      </form>

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="success" onClose={() => setMessage('')}>{message}</Alert>

      {bookings?.length === 0 && (
        <div className="empty">
          <p>No bookings found for this number.</p>
          <Link to="/" className="btn">Book a show</Link>
        </div>
      )}

      <div className="booking-list">
        {bookings?.map((b) => {
          const cancelled = b.status === 'CANCELLED'
          return (
            <div key={b.id} className={`card booking ${cancelled ? 'is-cancelled' : ''}`}>
              <div className="booking-main">
                <div className="booking-title">
                  <strong>{b.movie_name}</strong>
                  <span className={`badge ${cancelled ? 'badge-grey' : b.show_has_started ? 'badge-blue' : 'badge-green'}`}>
                    {cancelled ? 'Cancelled' : b.show_has_started ? 'Show started' : 'Confirmed'}
                  </span>
                </div>
                <div className="muted small">
                  {b.theatre_name} · {formatDateTime(b.start_time)}
                </div>
                <div className="small">
                  Seats <strong>{b.seats.join(', ')}</strong> · Ref <span className="ref">{b.reference}</span>
                </div>
              </div>
              {!cancelled && !b.show_has_started && (
                <button className="btn btn-danger" onClick={() => cancel(b)} disabled={cancellingId === b.id}>
                  {cancellingId === b.id ? 'Cancelling…' : 'Cancel'}
                </button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
