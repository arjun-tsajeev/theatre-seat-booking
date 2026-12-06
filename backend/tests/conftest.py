"""Tests run against a real Postgres database called <main db name>_test.

Run inside Docker:  docker compose exec backend pytest -v
"""

import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# Point the app at a separate test database BEFORE importing it.
load_dotenv()  # so local runs pick up backend/.env
_main_url = make_url(
    os.getenv("DATABASE_URL", "postgresql+psycopg://booking:booking@localhost:5433/booking")
)
_test_db = f"{_main_url.database}_test"
_admin_engine = create_engine(_main_url, isolation_level="AUTOCOMMIT")
with _admin_engine.connect() as conn:
    exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": _test_db})
    if not exists:
        conn.execute(text(f'CREATE DATABASE "{_test_db}"'))
_admin_engine.dispose()
os.environ["DATABASE_URL"] = _main_url.set(database=_test_db).render_as_string(hide_password=False)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.models import booking as m  # noqa: E402
from app.main import app  # noqa: E402

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client():
    # No "with" block, so the app's startup seeding does not run against the test DB.
    return TestClient(app)


@pytest.fixture(autouse=True)
def clean_tables():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE booking_seats, bookings, shows, seats, theatres RESTART IDENTITY CASCADE"))
    yield


def make_theatre(db, name="Test Hall", rows="AB", per_row=5) -> m.Theatre:
    theatre = m.Theatre(name=name, location="Test")
    theatre.seats = [m.Seat(row_label=r, seat_number=n) for r in rows for n in range(1, per_row + 1)]
    db.add(theatre)
    db.commit()
    return theatre


def make_show(db, theatre, hours_from_now=24, duration=120) -> m.Show:
    show = m.Show(
        theatre_id=theatre.id,
        movie_name="Test Movie",
        start_time=datetime.now(timezone.utc) + timedelta(hours=hours_from_now),
        duration_minutes=duration,
    )
    db.add(show)
    db.commit()
    return show


@pytest.fixture()
def show(db):
    """A future show in a 2x5 theatre (seat ids 1..10)."""
    return make_show(db, make_theatre(db))
