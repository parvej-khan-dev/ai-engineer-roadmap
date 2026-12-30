from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import psycopg
from psycopg import errors, sql

from db import get_db
from schemas import (
    AppointmentCreate,
    AppointmentPatch,
    AppointmentResponse,
    AppointmentStatus,
    AppointmentUpdate,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])

_UPDATABLE_FIELDS = ("patient_id", "doctor_id", "appointment_date", "fee", "status")
_SELECT_COLUMNS = "appointment_id, patient_id, doctor_id, appointment_date, fee, status"


def _fk_error_detail(exc: errors.ForeignKeyViolation) -> str:
    constraint = exc.diag.constraint_name or ""
    if "patient_id" in constraint:
        return "Referenced patient_id does not exist."
    if "doctor_id" in constraint:
        return "Referenced doctor_id does not exist."
    return str(exc.diag.message_primary or "Invalid foreign key reference.")


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(
    patient_id: str | None = Query(default=None),
    doctor_id: str | None = Query(default=None),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    appointment_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    conn: psycopg.Connection = Depends(get_db),
) -> list[dict]:
    """Return appointments with optional filtering by patient, doctor, status, or date."""
    conditions: list[sql.Composable] = []
    params: list = []

    if patient_id is not None:
        conditions.append(sql.SQL("patient_id = %s"))
        params.append(patient_id)
    if doctor_id is not None:
        conditions.append(sql.SQL("doctor_id = %s"))
        params.append(doctor_id)
    if status_filter is not None:
        conditions.append(sql.SQL("status = %s"))
        params.append(status_filter)
    if appointment_date is not None:
        conditions.append(sql.SQL("appointment_date = %s"))
        params.append(appointment_date)

    query = sql.SQL(f"SELECT {_SELECT_COLUMNS} FROM appointments")
    if conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)
    query += sql.SQL(" ORDER BY appointment_id LIMIT %s OFFSET %s")
    params.extend([limit, offset])

    return conn.execute(query, params).fetchall()


@router.get("/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(
    appointment_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Return a single appointment by ID."""
    row = conn.execute(
        f"SELECT {_SELECT_COLUMNS} FROM appointments WHERE appointment_id = %s",
        (appointment_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment '{appointment_id}' not found.",
        )
    return row


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Create a new appointment with an auto-generated appointment_id."""
    try:
        return conn.execute(
            f"""
            INSERT INTO appointments (patient_id, doctor_id, appointment_date, fee, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING {_SELECT_COLUMNS}
            """,
            (
                payload.patient_id,
                payload.doctor_id,
                payload.appointment_date,
                payload.fee,
                payload.status,
            ),
        ).fetchone()
    except errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Generated appointment_id conflicted with an existing record.",
        ) from exc
    except errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_fk_error_detail(exc),
        ) from exc
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc


@router.put("/{appointment_id}", response_model=AppointmentResponse)
def update_appointment(
    appointment_id: str,
    payload: AppointmentUpdate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Replace all mutable fields of an existing appointment."""
    try:
        row = conn.execute(
            f"""
            UPDATE appointments
            SET patient_id = %s, doctor_id = %s, appointment_date = %s, fee = %s, status = %s
            WHERE appointment_id = %s
            RETURNING {_SELECT_COLUMNS}
            """,
            (
                payload.patient_id,
                payload.doctor_id,
                payload.appointment_date,
                payload.fee,
                payload.status,
                appointment_id,
            ),
        ).fetchone()
    except errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_fk_error_detail(exc),
        ) from exc
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment '{appointment_id}' not found.",
        )
    return row


@router.patch("/{appointment_id}", response_model=AppointmentResponse)
def patch_appointment(
    appointment_id: str,
    payload: AppointmentPatch,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Partially update an existing appointment."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided to update.",
        )
    for field, value in updates.items():
        if value is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field}' cannot be null.",
            )

    assignments = [
        sql.SQL("{} = %s").format(sql.Identifier(col))
        for col in _UPDATABLE_FIELDS
        if col in updates
    ]
    params = [updates[col] for col in _UPDATABLE_FIELDS if col in updates]
    params.append(appointment_id)

    query = sql.SQL(
        f"UPDATE appointments SET {{}} WHERE appointment_id = %s RETURNING {_SELECT_COLUMNS}"
    ).format(sql.SQL(", ").join(assignments))

    try:
        row = conn.execute(query, params).fetchone()
    except errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_fk_error_detail(exc),
        ) from exc
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment '{appointment_id}' not found.",
        )
    return row


@router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_appointment(
    appointment_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> Response:
    """Delete an appointment."""
    row = conn.execute(
        "DELETE FROM appointments WHERE appointment_id = %s RETURNING appointment_id",
        (appointment_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment '{appointment_id}' not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
