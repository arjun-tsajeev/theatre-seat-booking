// Small wrapper around fetch. Every error becomes an ApiError with the server's message.

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', body } = {}) {
  let res
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, "Can't reach the server. Please check your connection and try again.")
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(res.status, data?.detail || `Something went wrong (error ${res.status}).`)
  }
  return data
}

export const api = {
  theatres: () => request('/theatres'),
  theatreShows: (theatreId) => request(`/theatres/${theatreId}/shows`),
  seatMap: (showId) => request(`/shows/${showId}/seats`),

  createHold: (showId, seatIds) =>
    request('/holds', { method: 'POST', body: { show_id: showId, seat_ids: seatIds } }),
  releaseHold: (bookingId) => request(`/holds/${bookingId}`, { method: 'DELETE' }),
  getBooking: (bookingId) => request(`/bookings/${bookingId}`),
  confirm: (bookingId, customerName, phone) =>
    request(`/bookings/${bookingId}/confirm`, {
      method: 'POST',
      body: { customer_name: customerName, phone },
    }),
  findBookings: (phone) => request(`/bookings?phone=${encodeURIComponent(phone)}`),
  cancel: (bookingId, phone) =>
    request(`/bookings/${bookingId}/cancel`, { method: 'POST', body: { phone } }),

  allShows: () => request('/shows'),
  createShow: (show) => request('/shows', { method: 'POST', body: show }),
}
