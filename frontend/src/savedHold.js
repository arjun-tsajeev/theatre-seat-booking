// Remembers the hold this browser tab made, per show, so that going back from checkout
// (browser Back button or "Change seats") gives the user their seats back to edit.
// There is no login, so the server can't tell which held seats are "mine"; the tab can.
// sessionStorage can be unavailable (privacy settings), so every access is guarded.

const key = (showId) => `hold:${showId}`

export function saveHold(showId, bookingId, seatIds) {
  try {
    sessionStorage.setItem(key(showId), JSON.stringify({ bookingId, seatIds }))
  } catch {
    // not critical: the hold still expires by itself
  }
}

// Returns the saved hold for this show (or null) and forgets it.
export function takeHold(showId) {
  try {
    const raw = sessionStorage.getItem(key(showId))
    sessionStorage.removeItem(key(showId))
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function clearHold(showId) {
  try {
    sessionStorage.removeItem(key(showId))
  } catch {
    // ignore
  }
}
