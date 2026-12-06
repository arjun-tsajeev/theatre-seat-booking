import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .api.routes import router
from .data.seed import seed_if_empty
from .db.session import Base, engine, wait_for_db
from .services.booking import AppError

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the container starts: wait for Postgres, create tables, add demo data.
    wait_for_db()
    Base.metadata.create_all(engine)
    seed_if_empty()
    yield


app = FastAPI(title="Theatre Seat Booking API", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Turn Pydantic's error list into one readable sentence for the UI."""
    messages = []
    for err in exc.errors():
        if err["type"] == "value_error":
            # Our own validators already write user-friendly sentences.
            messages.append(err["msg"].removeprefix("Value error, "))
        else:
            field = err["loc"][-1] if err["loc"] else "request"
            messages.append(f"{field}: {err['msg']}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})


@app.get("/api/health")
def health():
    return {"status": "ok"}
