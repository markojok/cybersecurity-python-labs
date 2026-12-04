"""FastAPI application for lab 3 (variant 5)."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from labs.lab03.config import DOMAIN_NAME, THRESHOLD, UNIT
from labs.lab03.database import initialize_database
from labs.lab03.routers import categories, records
from shared.student import GROUP_NAME, STUDENT_NAME, VARIANT_NUMBER


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create missing tables before the application starts."""
    initialize_database()
    yield


app = FastAPI(
    title=DOMAIN_NAME,
    description=(
        f"Web API для обліку спрацювань засобів захисту. "
        f"Одиниця вимірювання: {UNIT}. "
        f"Поріг для варіанта {VARIANT_NUMBER}: {THRESHOLD}."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(categories.router)
app.include_router(records.router)


@app.get("/ping", tags=["system"], summary="Перевірка доступності API")
def ping() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/student", tags=["system"], summary="Дані студента")
def student() -> dict[str, object]:
    return {
        "student_name": STUDENT_NAME,
        "group_name": GROUP_NAME,
        "variant_number": VARIANT_NUMBER,
    }
