import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.booking import (
    BookingOut,
    CancelIn,
    ConfirmIn,
    HoldCreate,
    SeatMapOut,
    ShowCreate,
    ShowOut,
    TheatreOut,
    normalize_phone,
)
from ..services.booking import AppError
from ..services import booking as services

router = APIRouter(prefix="/api")


# ---------- theatres & shows (user side) ----------


@router.get("/theatres", response_model=list[TheatreOut])
def list_theatres(db: Session = Depends(get_db)):
    return services.list_theatres(db)


@router.get("/theatres/{theatre_id}/shows", response_model=list[ShowOut])
def list_theatre_shows(theatre_id: int, db: Session = Depends(get_db)):
    """Upcoming shows of one theatre."""
    return services.list_shows(db, theatre_id=theatre_id)


@router.get("/shows/{show_id}/seats", response_model=SeatMapOut)
def seat_map(show_id: int, db: Session = Depends(get_db)):
    return services.get_seat_map(db, show_id)


# ---------- admin ----------


@router.get("/shows", response_model=list[ShowOut])
def list_all_shows(include_past: bool = False, db: Session = Depends(get_db)):
    """All shows across theatres (used by the admin screen)."""
    return services.list_shows(db, upcoming_only=not include_past)


@router.post("/shows", response_model=ShowOut, status_code=201)
def create_show(body: ShowCreate, db: Session = Depends(get_db)):
    return services.create_show(db, body)


# ---------- booking flow: hold -> confirm -> (cancel) ----------


@router.post("/holds", response_model=BookingOut, status_code=201)
def create_hold(body: HoldCreate, db: Session = Depends(get_db)):
    """Reserve seats for 5 minutes while the user enters their details."""
    booking = services.hold_seats(db, body.show_id, body.seat_ids)
    return services.booking_to_dict(booking)


@router.delete("/holds/{booking_id}", status_code=204)
def release_hold(booking_id: uuid.UUID, db: Session = Depends(get_db)):
    services.release_hold(db, booking_id)
    return Response(status_code=204)


@router.post("/bookings/{booking_id}/confirm", response_model=BookingOut)
def confirm_booking(booking_id: uuid.UUID, body: ConfirmIn, db: Session = Depends(get_db)):
    booking = services.confirm_booking(db, booking_id, body.customer_name, body.phone)
    return services.booking_to_dict(booking)


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: uuid.UUID, db: Session = Depends(get_db)):
    return services.booking_to_dict(services.get_booking(db, booking_id))


@router.get("/bookings", response_model=list[BookingOut])
def find_bookings(phone: str = Query(..., description="Phone number used when booking"), db: Session = Depends(get_db)):
    try:
        normalized = normalize_phone(phone)
    except ValueError as exc:
        raise AppError(422, str(exc))
    return [services.booking_to_dict(b) for b in services.find_bookings_by_phone(db, normalized)]


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: uuid.UUID, body: CancelIn, db: Session = Depends(get_db)):
    booking = services.cancel_booking(db, booking_id, body.phone)
    return services.booking_to_dict(booking)
