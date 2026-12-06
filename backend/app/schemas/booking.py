import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator

MAX_SEATS_PER_BOOKING = 10

_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


def normalize_phone(value: str) -> str:
    """'+91 98765-43210' -> '+919876543210'. Raises ValueError if it is not a phone number."""
    cleaned = re.sub(r"[\s\-()]", "", value or "")
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Enter a valid phone number (7 to 15 digits)")
    return cleaned


# ---------- requests ----------


class ShowCreate(BaseModel):
    theatre_id: int
    movie_name: str = Field(min_length=1, max_length=200)
    start_time: AwareDatetime  # must include a timezone, e.g. 2026-12-05T18:30:00Z
    duration_minutes: int = Field(default=150, ge=30, le=400)

    @field_validator("movie_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Movie name is required")
        return v


class HoldCreate(BaseModel):
    show_id: int
    seat_ids: list[int] = Field(min_length=1, max_length=MAX_SEATS_PER_BOOKING)

    @field_validator("seat_ids")
    @classmethod
    def no_duplicates(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("The same seat was selected more than once")
        return v


class ConfirmIn(BaseModel):
    customer_name: str = Field(min_length=2, max_length=100)
    phone: str

    @field_validator("customer_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Please enter your name")
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return normalize_phone(v)


class CancelIn(BaseModel):
    phone: str

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return normalize_phone(v)


# ---------- responses ----------


class TheatreOut(BaseModel):
    id: int
    name: str
    location: str
    total_seats: int


class ShowOut(BaseModel):
    id: int
    theatre_id: int
    theatre_name: str
    movie_name: str
    start_time: datetime
    duration_minutes: int
    total_seats: int
    available_seats: int
    has_started: bool


class SeatOut(BaseModel):
    id: int
    row: str
    number: int
    status: Literal["available", "held", "booked"]


class SeatMapOut(BaseModel):
    show: ShowOut
    seats: list[SeatOut]


class BookingOut(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    show_id: int
    movie_name: str
    theatre_name: str
    start_time: datetime
    show_has_started: bool
    seats: list[str]
    customer_name: str | None
    phone: str | None
    created_at: datetime
    expires_at: datetime | None
    expires_in_seconds: int | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
