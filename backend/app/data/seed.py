"""Demo data, inserted only when the database is empty (first container start)."""

import logging
import string
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select

from ..db.session import Base, SessionLocal, engine
from ..models import booking as m

logger = logging.getLogger(__name__)

# Show times are chosen as Indian wall-clock times and stored in UTC.
IST = timezone(timedelta(hours=5, minutes=30))

# (name, location, number of rows, seats per row) - different layouts per theatre
THEATRES = [
    ("Galaxy Cinema", "MG Road", 10, 12),
    ("Riverside Theatre", "Lakeshore Mall", 8, 10),
    ("Starlight Studio", "Old Town", 6, 8),
]

MOVIES = [
    ("The Last Voyage", 150),
    ("Echoes of Tomorrow", 135),
    ("Midnight Lane", 120),
    ("The Quiet Garden", 110),
    ("Neon Skies", 140),
]

SHOW_TIMES = [time(10, 0), time(14, 0), time(18, 30)]
DEMO_PHONE = "9876543210"


def seed_if_empty() -> None:
    with SessionLocal() as db:
        if db.scalar(select(m.Theatre.id).limit(1)) is not None:
            logger.info("Database already has data, skipping seed")
            return

        now = datetime.now(timezone.utc)
        today = now.astimezone(IST).date()
        demo_done: set[int] = set()

        for t_index, (name, location, rows, per_row) in enumerate(THEATRES):
            theatre = m.Theatre(name=name, location=location)
            theatre.seats = [
                m.Seat(row_label=row, seat_number=n)
                for row in string.ascii_uppercase[:rows]
                for n in range(1, per_row + 1)
            ]
            db.add(theatre)
            db.flush()

            for day in range(4):
                for slot, show_time in enumerate(SHOW_TIMES):
                    start = datetime.combine(today + timedelta(days=day), show_time, IST)
                    if start <= now:
                        continue
                    movie, duration = MOVIES[(t_index + day + slot) % len(MOVIES)]
                    show = m.Show(
                        theatre_id=theatre.id,
                        movie_name=movie,
                        start_time=start.astimezone(timezone.utc),
                        duration_minutes=duration,
                    )
                    db.add(show)
                    db.flush()

                    # One confirmed demo booking on each theatre's first show, so the seat map
                    # already shows booked seats and "My bookings" works with DEMO_PHONE.
                    if theatre.id not in demo_done:
                        demo_done.add(theatre.id)
                        middle = [s for s in theatre.seats if s.row_label == "C"][2:5]
                        booking = m.Booking(
                            show_id=show.id,
                            status=m.CONFIRMED,
                            customer_name="Demo User",
                            phone=DEMO_PHONE,
                            confirmed_at=now,
                        )
                        booking.seats = [
                            m.BookingSeat(show_id=show.id, seat_id=s.id) for s in middle
                        ]
                        db.add(booking)

        db.commit()
        logger.info("Seeded %s theatres with shows", len(THEATRES))


if __name__ == "__main__":
    # Manual run from backend/:  python -m app.data.seed
    # Creates missing tables, then seeds only if the database is empty.
    logging.basicConfig(level=logging.INFO)
    Base.metadata.create_all(engine)
    seed_if_empty()
