"""All backend settings in one place.

Values come from environment variables. For local runs without Docker you can put them
in backend/.env (copy .env.example). Real environment variables, such as the ones
docker-compose sets, always win over the .env file.
"""

import os

from dotenv import load_dotenv

load_dotenv()  # reads backend/.env if it exists; does not override existing variables

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://booking:booking@localhost:5433/booking"
)
HOLD_MINUTES = int(os.getenv("HOLD_MINUTES", "5"))
