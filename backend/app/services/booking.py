"""Booking logic. Every rule about seats, holds and cancellations lives in this file.

How double booking is prevented (two layers):
  1. hold_seats() locks the show row (SELECT ... FOR UPDATE). Requests for the SAME show
     therefore run one after another, so the "is this seat free?" check is always accurate
     and the user gets a precise message ("A3 was just taken").
  2. The partial unique index uq_active_seat_per_show (see models.py) makes it impossible
     for the database to store two active bookings of one seat for one show. Even if the
     code above had a bug, the second insert would fail and we return 409.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..core.config import HOLD_MINUTES
from ..models import booking as m
from ..models.booking import utcnow
from ..schemas.booking import ShowCreate

class AppError(Exception):
    """An expected error that is shown to the user as {"detail": message}."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


# ---------------------------------------------------------------- holds expiry


def release_expired_holds(db: Session, show_id: int | None = None) -> None:
    """Mark holds older than 5 minutes as EXPIRED and free their seats.

    Called at the start of every request that reads or changes seat availability,
    so expired seats are released "automatically" without needing a background job.
    The caller commits.
    """
    stmt = (
        update(m.Booking)
        .where(m.Booking.status == m.HELD, m.Booking.expires_at <= utcnow())
        .values(status=m.EXPIRED)
        .returning(m.Booking.id)
    )
    if show_id is not None:
        stmt = stmt.where(m.Booking.show_id == show_id)
    # Expire the bookings first and free exactly those ids, so a hold that expires
    # between the two statements can never end up EXPIRED but still blocking seats.
    expired_ids = list(db.scalars(stmt))
    if expired_ids:
        db.execute(
            update(m.BookingSeat)
            .where(m.BookingSeat.booking_id.in_(expired_ids))
            .values(is_active=False)
        )


# ---------------------------------------------------------------- reads


def _show_query():
    """Shows joined with their theatre name, total seats and currently taken seats."""
    total = (
        select(m.Seat.theatre_id, func.count().label("total"))
        .group_by(m.Seat.theatre_id)
        .subquery()
    )
    taken = (
        select(m.BookingSeat.show_id, func.count().label("taken"))
        .where(m.BookingSeat.is_active)
        .group_by(m.BookingSeat.show_id)
        .subquery()
    )
    return (
        select(m.Show, m.Theatre.name, total.c.total, func.coalesce(taken.c.taken, 0))
        .join(m.Theatre, m.Theatre.id == m.Show.theatre_id)
        .join(total, total.c.theatre_id == m.Show.theatre_id)
        .outerjoin(taken, taken.c.show_id == m.Show.id)
        .order_by(m.Show.start_time)
    )


def _show_dict(show: m.Show, theatre_name: str, total: int, taken: int) -> dict:
    return {
        "id": show.id,
        "theatre_id": show.theatre_id,
        "theatre_name": theatre_name,
        "movie_name": show.movie_name,
        "start_time": show.start_time,
        "duration_minutes": show.duration_minutes,
        "total_seats": total,
        "available_seats": total - taken,
        "has_started": show.start_time <= utcnow(),
    }


def list_theatres(db: Session) -> list[dict]:
    rows = db.execute(
        select(m.Theatre, func.count(m.Seat.id))
        .join(m.Seat, m.Seat.theatre_id == m.Theatre.id)
        .group_by(m.Theatre.id)
        .order_by(m.Theatre.name)
    ).all()
    return [
        {"id": t.id, "name": t.name, "location": t.location, "total_seats": n} for t, n in rows
    ]


def list_shows(db: Session, theatre_id: int | None = None, upcoming_only: bool = True) -> list[dict]:
    release_expired_holds(db)
    db.commit()
    query = _show_query()
    if theatre_id is not None:
        if db.get(m.Theatre, theatre_id) is None:
            raise AppError(404, "Theatre not found")
        query = query.where(m.Show.theatre_id == theatre_id)
    if upcoming_only:
        query = query.where(m.Show.start_time > utcnow())
    return [_show_dict(*row) for row in db.execute(query).all()]


def get_show(db: Session, show_id: int) -> dict:
    row = db.execute(_show_query().where(m.Show.id == show_id)).first()
    if row is None:
        raise AppError(404, "Show not found")
    return _show_dict(*row)


def get_seat_map(db: Session, show_id: int) -> dict:
    release_expired_holds(db, show_id)
    db.commit()
    show = get_show(db, show_id)
    rows = db.execute(
        select(m.Seat, m.Booking.status)
        .outerjoin(
            m.BookingSeat,
            (m.BookingSeat.seat_id == m.Seat.id)
            & (m.BookingSeat.show_id == show_id)
            & m.BookingSeat.is_active,
        )
        .outerjoin(m.Booking, m.Booking.id == m.BookingSeat.booking_id)
        .where(m.Seat.theatre_id == show["theatre_id"])
        .order_by(m.Seat.row_label, m.Seat.seat_number)
    ).all()
    status_map = {None: "available", m.HELD: "held", m.CONFIRMED: "booked"}
    seats = [
        {"id": s.id, "row": s.row_label, "number": s.seat_number, "status": status_map[st]}
        for s, st in rows
    ]
    return {"show": show, "seats": seats}


def booking_to_dict(b: m.Booking) -> dict:
    now = utcnow()
    expires_in = None
    if b.status == m.HELD and b.expires_at is not None:
        expires_in = max(0, int((b.expires_at - now).total_seconds()))
    return {
        "id": b.id,
        "reference": b.reference,
        "status": b.status,
        "show_id": b.show_id,
        "movie_name": b.show.movie_name,
        "theatre_name": b.show.theatre.name,
        "start_time": b.show.start_time,
        "show_has_started": b.show.start_time <= now,
        "seats": sorted(
            (bs.seat.label for bs in b.seats),
            key=lambda label: (label[0], int(label[1:])),
        ),
        "customer_name": b.customer_name,
        "phone": b.phone,
        "created_at": b.created_at,
        "expires_at": b.expires_at,
        "expires_in_seconds": expires_in,
        "confirmed_at": b.confirmed_at,
        "cancelled_at": b.cancelled_at,
    }


def _load_booking(db: Session, booking_id: uuid.UUID, lock: bool = False) -> m.Booking:
    query = (
        select(m.Booking)
        .where(m.Booking.id == booking_id)
        .options(
            selectinload(m.Booking.seats).selectinload(m.BookingSeat.seat),
            selectinload(m.Booking.show).selectinload(m.Show.theatre),
        )
    )
    if lock:
        query = query.with_for_update(of=m.Booking)
    booking = db.scalars(query).first()
    if booking is None:
        raise AppError(404, "Booking not found")
    return booking


def get_booking(db: Session, booking_id: uuid.UUID) -> m.Booking:
    release_expired_holds(db)
    db.commit()
    return _load_booking(db, booking_id)


def find_bookings_by_phone(db: Session, phone: str) -> list[m.Booking]:
    return list(
        db.scalars(
            select(m.Booking)
            .join(m.Show, m.Show.id == m.Booking.show_id)
            .where(m.Booking.phone == phone, m.Booking.status.in_([m.CONFIRMED, m.CANCELLED]))
            .options(
                selectinload(m.Booking.seats).selectinload(m.BookingSeat.seat),
                selectinload(m.Booking.show).selectinload(m.Show.theatre),
            )
            .order_by(m.Show.start_time.desc(), m.Booking.created_at.desc())
        )
    )


# ---------------------------------------------------------------- writes


def create_show(db: Session, data: ShowCreate) -> dict:
    # Lock the theatre so two admins can't create overlapping shows at the same moment.
    theatre = db.get(m.Theatre, data.theatre_id, with_for_update=True)
    if theatre is None:
        raise AppError(404, "Theatre not found")
    if data.start_time <= utcnow():
        raise AppError(422, "Start time must be in the future")

    new_start = data.start_time
    new_end = new_start + timedelta(minutes=data.duration_minutes)
    # The theatre has ONE screen, so shows must not overlap. Shows are at most 400 min long,
    # so only shows starting within the previous 400 minutes can overlap.
    candidates = db.scalars(
        select(m.Show).where(
            m.Show.theatre_id == theatre.id,
            m.Show.start_time < new_end,
            m.Show.start_time > new_start - timedelta(minutes=400),
        )
    ).all()
    for other in candidates:
        other_end = other.start_time + timedelta(minutes=other.duration_minutes)
        if other.start_time < new_end and new_start < other_end:
            raise AppError(
                409,
                f'This time overlaps with "{other.movie_name}" in {theatre.name}. '
                "A theatre has one screen, so shows cannot overlap.",
            )

    show = m.Show(
        theatre_id=theatre.id,
        movie_name=data.movie_name,
        start_time=data.start_time,
        duration_minutes=data.duration_minutes,
    )
    db.add(show)
    db.commit()
    return get_show(db, show.id)


def hold_seats(db: Session, show_id: int, seat_ids: list[int]) -> m.Booking:
    """Step 1 of booking: reserve the seats for HOLD_MINUTES while the user checks out."""
    show = db.get(m.Show, show_id, with_for_update=True)  # serialises holds for this show
    if show is None:
        raise AppError(404, "Show not found")
    if show.start_time <= utcnow():
        raise AppError(409, "This show has already started. Booking is closed.")

    release_expired_holds(db, show_id)

    seats = db.scalars(select(m.Seat).where(m.Seat.id.in_(seat_ids))).all()
    if len(seats) != len(seat_ids) or any(s.theatre_id != show.theatre_id for s in seats):
        raise AppError(400, "Some of the selected seats do not exist in this theatre.")

    taken = db.scalars(
        select(m.Seat)
        .join(m.BookingSeat, m.BookingSeat.seat_id == m.Seat.id)
        .where(
            m.BookingSeat.show_id == show_id,
            m.BookingSeat.is_active,
            m.Seat.id.in_(seat_ids),
        )
        .order_by(m.Seat.row_label, m.Seat.seat_number)
    ).all()
    if taken:
        labels = ", ".join(s.label for s in taken)
        raise AppError(
            409,
            f"Sorry, {labels} {'was' if len(taken) == 1 else 'were'} just taken by someone else. "
            "Please choose different seats.",
        )

    booking = m.Booking(
        show_id=show_id,
        status=m.HELD,
        expires_at=utcnow() + timedelta(minutes=HOLD_MINUTES),
    )
    booking.seats = [m.BookingSeat(show_id=show_id, seat_id=s.id) for s in seats]
    db.add(booking)
    try:
        db.commit()
    except IntegrityError:
        # Safety net: the unique index caught a double booking that slipped past the check.
        db.rollback()
        raise AppError(409, "One or more of these seats were just taken. Please choose again.")
    return _load_booking(db, booking.id)


def _expire_now(db: Session, booking: m.Booking) -> None:
    booking.status = m.EXPIRED
    for bs in booking.seats:
        bs.is_active = False


def confirm_booking(db: Session, booking_id: uuid.UUID, customer_name: str, phone: str) -> m.Booking:
    """Step 2 of booking: turn a valid hold into a confirmed booking."""
    booking = _load_booking(db, booking_id, lock=True)

    if booking.status == m.CONFIRMED:
        db.commit()
        return booking  # idempotent: a double-click or retry gets the same booking back
    if booking.status == m.CANCELLED:
        db.commit()
        raise AppError(409, "This hold was released. Please select your seats again.")
    if booking.status == m.EXPIRED or booking.expires_at <= utcnow():
        if booking.status == m.HELD:
            _expire_now(db, booking)
        db.commit()
        raise AppError(
            410,
            f"Your {HOLD_MINUTES}-minute hold expired and the seats were released. "
            "Please select your seats again.",
        )
    if booking.show.start_time <= utcnow():
        db.commit()
        raise AppError(409, "This show has already started. Booking is closed.")

    booking.status = m.CONFIRMED
    booking.customer_name = customer_name
    booking.phone = phone
    booking.confirmed_at = utcnow()
    db.commit()
    return booking


def release_hold(db: Session, booking_id: uuid.UUID) -> None:
    """User left checkout ("Change seats"): give the seats back immediately."""
    booking = _load_booking(db, booking_id, lock=True)
    if booking.status != m.HELD:
        db.commit()
        if booking.status == m.CONFIRMED:
            raise AppError(409, "This booking is already confirmed. Use cancel instead.")
        return  # already expired or released: nothing to do
    booking.status = m.CANCELLED
    booking.cancelled_at = utcnow()
    for bs in booking.seats:
        bs.is_active = False
    db.commit()


def cancel_booking(db: Session, booking_id: uuid.UUID, phone: str) -> m.Booking:
    booking = _load_booking(db, booking_id, lock=True)
    if booking.phone != phone:
        db.commit()
        # Same message as "not found" so a wrong phone doesn't reveal that the booking exists.
        raise AppError(404, "No booking found for this phone number.")
    if booking.status == m.CANCELLED:
        db.commit()
        raise AppError(409, "This booking is already cancelled.")
    if booking.status != m.CONFIRMED:
        db.commit()
        raise AppError(409, "Only confirmed bookings can be cancelled.")
    if booking.show.start_time <= utcnow():
        db.commit()
        raise AppError(409, "This show has already started, so the booking can no longer be cancelled.")

    booking.status = m.CANCELLED
    booking.cancelled_at = utcnow()
    for bs in booking.seats:
        bs.is_active = False  # seats become available again
    db.commit()
    return booking
