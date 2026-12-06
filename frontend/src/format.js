// Dates come from the API in UTC; we show them in the browser's local time.

export const formatDate = (iso) =>
  new Date(iso).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })

export const formatTime = (iso) =>
  new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })

export const formatDateTime = (iso) => `${formatDate(iso)}, ${formatTime(iso)}`

export const dayKey = (iso) => new Date(iso).toDateString()

export const formatDuration = (minutes) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`

export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`
