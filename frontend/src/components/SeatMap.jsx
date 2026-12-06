// Draws the seat grid. Seats are grouped by row letter, with the screen on top.

export default function SeatMap({ seats, selectedIds, onToggle }) {
  const rows = []
  for (const seat of seats) {
    const last = rows[rows.length - 1]
    if (last && last.label === seat.row) last.seats.push(seat)
    else rows.push({ label: seat.row, seats: [seat] })
  }

  return (
    <div className="seatmap">
      <div className="screen">SCREEN THIS WAY</div>
      <div className="seat-rows">
        {rows.map((row) => (
          <div className="seat-row" key={row.label}>
            <span className="row-label">{row.label}</span>
            {row.seats.map((seat) => {
              const selected = selectedIds.has(seat.id)
              const status = selected ? 'selected' : seat.status
              const label = `${seat.row}${seat.number}`
              return (
                <button
                  key={seat.id}
                  className={`seat seat-${status}`}
                  disabled={seat.status !== 'available'}
                  onClick={() => onToggle(seat)}
                  title={`${label} · ${status === 'held' ? 'on hold by another user' : status}`}
                  aria-label={`Seat ${label}, ${status}`}
                  aria-pressed={selected}
                >
                  {seat.number}
                </button>
              )
            })}
            <span className="row-label">{row.label}</span>
          </div>
        ))}
      </div>
      <div className="legend">
        <span><i className="seat seat-available" /> Available</span>
        <span><i className="seat seat-selected" /> Your selection</span>
        <span><i className="seat seat-held" /> On hold</span>
        <span><i className="seat seat-booked" /> Booked</span>
      </div>
    </div>
  )
}
