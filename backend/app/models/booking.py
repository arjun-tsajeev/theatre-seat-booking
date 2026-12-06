import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Booking lifecycle: HELD -> CONFIRMED -> CANCELLED
#                    HELD -> EXPIRED   (5 minutes passed without confirm)
#                    HELD -> CANCELLED (user released the hold)
HELD = "HELD"
CONFIRMED = "CONFIRMED"
CANCELLED = "CANCELLED"
EXPIRED = "EXPIRED"


class Theatre(Base):
    __tablename__ = "theatres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    location: Mapped[str] = mapped_column(String(200))

    seats: Mapped[list["Seat"]] = relationship(back_populates="theatre")


class Seat(Base):
    """A physical seat in a theatre's single screen. The layout is just the set of rows here."""

    __tablename__ = "seats"
    __table_args__ = (UniqueConstraint("theatre_id", "row_label", "seat_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    theatre_id: Mapped[int] = mapped_column(ForeignKey("theatres.id", ondelete="CASCADE"))
    row_label: Mapped[str] = mapped_column(String(2))
    seat_number: Mapped[int]

    theatre: Mapped[Theatre] = relationship(back_populates="seats")

    @property
    def label(self) -> str:
        return f"{self.row_label}{self.seat_number}"


class Show(Base):
    __tablename__ = "shows"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_show_duration_positive"),
        Index("ix_shows_theatre_start", "theatre_id", "start_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    theatre_id: Mapped[int] = mapped_column(ForeignKey("theatres.id", ondelete="CASCADE"))
    movie_name: Mapped[str] = mapped_column(String(200))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    theatre: Mapped[Theatre] = relationship()


class Booking(Base):
    """One booking = one or more seats for one show. Starts as a 5-minute HELD checkout."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('HELD', 'CONFIRMED', 'CANCELLED', 'EXPIRED')", name="ck_booking_status"
        ),
        CheckConstraint(
            "status <> 'CONFIRMED' OR (customer_name IS NOT NULL AND phone IS NOT NULL)",
            name="ck_confirmed_has_customer",
        ),
        Index("ix_bookings_phone", "phone"),
        Index("ix_bookings_status_expires", "status", "expires_at"),
    )

    # UUID so the id can be handed to the browser without being guessable.
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    show_id: Mapped[int] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    customer_name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    show: Mapped[Show] = relationship()
    seats: Mapped[list["BookingSeat"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan"
    )

    @property
    def reference(self) -> str:
        return str(self.id)[:8].upper()


class BookingSeat(Base):
    """A seat inside a booking.

    show_id is copied here from the booking on purpose: it lets the partial unique index
    below guarantee, inside the database, that a seat can be actively held/booked by
    at most ONE booking per show - no matter how many requests race each other.
    When a booking is cancelled or its hold expires, its rows get is_active = false,
    which frees the seat while keeping the history.
    """

    __tablename__ = "booking_seats"
    __table_args__ = (
        Index(
            "uq_active_seat_per_show",
            "show_id",
            "seat_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    show_id: Mapped[int] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"))
    seat_id: Mapped[int] = mapped_column(ForeignKey("seats.id", ondelete="CASCADE"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))

    booking: Mapped[Booking] = relationship(back_populates="seats")
    seat: Mapped[Seat] = relationship()
