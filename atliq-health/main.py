from fastapi import FastAPI, HTTPException, status

from db import init_db
from routers import appointments, doctors, patients, reports

app = FastAPI(title="AtliQ Health API")

app.include_router(doctors.router)
app.include_router(patients.router)
app.include_router(appointments.router)
app.include_router(reports.router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return basic service liveness status."""
    return {"status": "ok"}


@app.get("/health/db")
def db_health_check() -> dict[str, str]:
    """Verify PostgreSQL connectivity."""
    try:
        init_db()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {exc}",
        ) from 1

    return {"status": "ok", "database": "connected"}

