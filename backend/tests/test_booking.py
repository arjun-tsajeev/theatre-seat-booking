from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import booking as m
from app.services import booking as services

from .conftest import make_show, make_theatre

PHONE = "9876543210"


def hold(client, show_id, seat_ids):
    return client.post("/api/holds", json={"show_id": show_id, "seat_ids": seat_ids})


def confirm(client, booking_id, phone=PHONE, name="Asha"):
    return client.post(
        f"/api/bookings/{booking_id}/confirm", json={"customer_name": name, "phone": phone}
    )


def book(client, show_id, seat_ids, phone=PHONE):
    res = hold(client, show_id, seat_ids)
    assert res.status_code == 201, res.text
    res = confirm(client, res.json()["id"], phone)
    assert res.status_code == 200, res.text
    return res.json()


def seat_status(client, show_id):
    seats = client.get(f"/api/shows/{show_id}/seats").json()["seats"]
    return {s["id"]: s["status"] for s in seats}


# ---------------------------------------------------------------- happy path


def test_hold_then_confirm_books_multiple_seats(client, show):
    res = hold(client, show.id, [1, 2, 3])
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "HELD"
    assert body["seats"] == ["A1", "A2", "A3"]
    assert 0 < body["expires_in_seconds"] <= 300
    assert seat_status(client, show.id)[1] == "held"

    res = confirm(client, body["id"], phone="+91 98765-43210")
    assert res.status_code == 200
    assert res.json()["status"] == "CONFIRMED"
    assert res.json()["phone"] == "+919876543210"  # normalised
    assert seat_status(client, show.id)[2] == "booked"


def test_confirm_twice_is_idempotent(client, show):
    booking_id = hold(client, show.id, [1]).json()["id"]
    assert confirm(client, booking_id).status_code == 200
    second = confirm(client, booking_id)
    assert second.status_code == 200
    assert second.json()["status"] == "CONFIRMED"


# ---------------------------------------------------------------- conflicts


def test_cannot_hold_seat_that_is_already_booked(client, show):
    book(client, show.id, [1, 2])
    res = hold(client, show.id, [2, 3])
    assert res.status_code == 409
    assert "A2" in res.json()["detail"]
    # Nothing from the failed request was reserved
    assert seat_status(client, show.id)[3] == "available"


def test_concurrent_holds_on_same_seat_only_one_wins(show):
    """20 users click the same seat at the same moment: exactly one gets it."""

    def attempt(_):
        with SessionLocal() as session:
            try:
                services.hold_seats(session, show.id, [5])
                return "ok"
            except services.AppError as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))

    assert results.count("ok") == 1
    assert results.count(409) == 19


def test_concurrent_overlapping_selections_never_double_book(show):
    """Users want overlapping seat sets (1-2, 2-3, 3-4, ...). No seat may end up held twice."""
    requests = [[i, i + 1] for i in range(1, 10)] * 3

    def attempt(seat_ids):
        with SessionLocal() as session:
            try:
                services.hold_seats(session, show.id, seat_ids)
            except services.AppError:
                pass

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        list(pool.map(attempt, requests))

    with SessionLocal() as session:
        active = session.execute(
            select(m.BookingSeat.seat_id, func.count())
            .where(m.BookingSeat.show_id == show.id, m.BookingSeat.is_active)
            .group_by(m.BookingSeat.seat_id)
        ).all()
    assert active, "at least one hold should succeed"
    assert all(count == 1 for _, count in active)


def test_same_seat_in_different_shows_is_independent(client, db, show):
    other = make_show(db, show.theatre, hours_from_now=48)
    book(client, show.id, [1])
    assert hold(client, other.id, [1]).status_code == 201


# ---------------------------------------------------------------- hold expiry


def _expire(db, booking_id):
    booking = db.get(m.Booking, booking_id)
    booking.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()


def test_expired_hold_cannot_be_confirmed_and_seats_are_released(client, db, show):
    booking_id = hold(client, show.id, [1, 2]).json()["id"]
    _expire(db, booking_id)

    res = confirm(client, booking_id)
    assert res.status_code == 410
    assert "expired" in res.json()["detail"]
    assert seat_status(client, show.id)[1] == "available"


def test_expired_hold_seats_can_be_taken_by_someone_else(client, db, show):
    booking_id = hold(client, show.id, [1]).json()["id"]
    _expire(db, booking_id)
    assert hold(client, show.id, [1]).status_code == 201


def test_released_hold_frees_seats(client, show):
    booking_id = hold(client, show.id, [1]).json()["id"]
    assert client.delete(f"/api/holds/{booking_id}").status_code == 204
    assert seat_status(client, show.id)[1] == "available"
    assert confirm(client, booking_id).status_code == 409


# ---------------------------------------------------------------- cancel


def test_cancel_frees_seats_for_rebooking(client, show):
    booking = book(client, show.id, [1, 2])
    res = client.post(f"/api/bookings/{booking['id']}/cancel", json={"phone": PHONE})
    assert res.status_code == 200
    assert res.json()["status"] == "CANCELLED"
    assert seat_status(client, show.id)[1] == "available"
    book(client, show.id, [1, 2], phone="9000000000")


def test_cancel_twice_returns_409(client, show):
    booking = book(client, show.id, [1])
    url = f"/api/bookings/{booking['id']}/cancel"
    assert client.post(url, json={"phone": PHONE}).status_code == 200
    res = client.post(url, json={"phone": PHONE})
    assert res.status_code == 409
    assert "already cancelled" in res.json()["detail"]


def test_cancel_with_wrong_phone_is_rejected(client, show):
    booking = book(client, show.id, [1])
    res = client.post(f"/api/bookings/{booking['id']}/cancel", json={"phone": "9111111111"})
    assert res.status_code == 404
    assert seat_status(client, show.id)[1] == "booked"


def test_lookup_by_phone(client, show):
    book(client, show.id, [1])
    book(client, show.id, [2], phone="9000000000")
    res = client.get("/api/bookings", params={"phone": "98765 43210"})
    assert res.status_code == 200
    assert [b["seats"] for b in res.json()] == [["A1"]]


# ---------------------------------------------------------------- show timing


def test_cannot_book_show_that_already_started(client, db):
    started = make_show(db, make_theatre(db), hours_from_now=-1)
    res = hold(client, started.id, [1])
    assert res.status_code == 409
    assert "already started" in res.json()["detail"]


def test_cannot_cancel_after_show_started(client, db, show):
    booking = book(client, show.id, [1])
    show_row = db.get(m.Show, show.id)
    show_row.start_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.commit()
    res = client.post(f"/api/bookings/{booking['id']}/cancel", json={"phone": PHONE})
    assert res.status_code == 409


# ---------------------------------------------------------------- validation


def test_invalid_requests_return_clear_errors(client, db, show):
    other_theatre = make_theatre(db, name="Other Hall")
    other_seat = other_theatre.seats[0].id

    assert hold(client, show.id, []).status_code == 422
    dup = hold(client, show.id, [1, 1])
    assert dup.status_code == 422
    assert "more than once" in dup.json()["detail"]
    assert hold(client, show.id, list(range(1, 12))).status_code == 422  # > 10 seats
    assert hold(client, show.id, [other_seat]).status_code == 400
    assert hold(client, 9999, [1]).status_code == 404

    booking_id = hold(client, show.id, [1]).json()["id"]
    bad_phone = confirm(client, booking_id, phone="12ab")
    assert bad_phone.status_code == 422
    assert "phone" in bad_phone.json()["detail"]


# ---------------------------------------------------------------- admin


def test_admin_cannot_create_overlapping_show(client, show):
    payload = {
        "theatre_id": show.theatre_id,
        "movie_name": "Clash",
        "start_time": (show.start_time + timedelta(minutes=60)).isoformat(),
        "duration_minutes": 120,
    }
    res = client.post("/api/shows", json=payload)
    assert res.status_code == 409

    payload["start_time"] = (show.start_time + timedelta(minutes=show.duration_minutes)).isoformat()
    assert client.post("/api/shows", json=payload).status_code == 201  # back-to-back is fine


def test_admin_cannot_create_show_in_the_past(client, show):
    res = client.post(
        "/api/shows",
        json={
            "theatre_id": show.theatre_id,
            "movie_name": "Old",
            "start_time": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        },
    )
    assert res.status_code == 422
