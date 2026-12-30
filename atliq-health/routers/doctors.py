from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import psycopg
from psycopg import errors, sql

from db import get_db
from schemas import DoctorCreate, DoctorPatch, DoctorResponse, DoctorUpdate

router = APIRouter(prefix="/doctors", tags=["doctors"])

_UPDATABLE_FIELDS = ("name", "specialty", "fee")


@router.get("", response_model=list[DoctorResponse])
def list_doctors(
    specialty: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    conn: psycopg.Connection = Depends(get_db),
) -> list[dict]:
    """Return doctors, optionally filtered by specialty."""
    conditions: list[sql.Composable] = []
    params: list = []

    if specialty is not None:
        conditions.append(sql.SQL("LOWER(specialty) = LOWER(%s)"))
        params.append(specialty)

    query = sql.SQL("SELECT doctor_id, name, specialty, fee FROM doctors")
    if conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)
    query += sql.SQL(" ORDER BY doctor_id LIMIT %s OFFSET %s")
    params.extend([limit, offset])

    return conn.execute(query, params).fetchall()


@router.get("/{doctor_id}", response_model=DoctorResponse)
def get_doctor(
    doctor_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Return a single doctor by ID."""
    row = conn.execute(
        "SELECT doctor_id, name, specialty, fee FROM doctors WHERE doctor_id = %s",
        (doctor_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor '{doctor_id}' not found.",
        )
    return row


@router.post("", response_model=DoctorResponse, status_code=status.HTTP_201_CREATED)
def create_doctor(
    payload: DoctorCreate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Create a new doctor with an auto-generated doctor_id."""
    try:
        return conn.execute(
            """
            INSERT INTO doctors (name, specialty, fee)
            VALUES (%s, %s, %s)
            RETURNING doctor_id, name, specialty, fee
            """,
            (payload.name, payload.specialty, payload.fee),
        ).fetchone()
    except errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Generated doctor_id conflicted with an existing record.",
        ) from exc
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc


@router.put("/{doctor_id}", response_model=DoctorResponse)
def update_doctor(
    doctor_id: str,
    payload: DoctorUpdate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Replace all mutable fields of an existing doctor."""
    try:
        row = conn.execute(
            """
            UPDATE doctors
            SET name = %s, specialty = %s, fee = %s
            WHERE doctor_id = %s
            RETURNING doctor_id, name, specialty, fee
            """,
            (payload.name, payload.specialty, payload.fee, doctor_id),
        ).fetchone()
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor '{doctor_id}' not found.",
        )
    return row


@router.patch("/{doctor_id}", response_model=DoctorResponse)
def patch_doctor(
    doctor_id: str,
    payload: DoctorPatch,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Partially update an existing doctor."""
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
    params.append(doctor_id)

    query = sql.SQL(
        "UPDATE doctors SET {} WHERE doctor_id = %s RETURNING doctor_id, name, specialty, fee"
    ).format(sql.SQL(", ").join(assignments))

    try:
        row = conn.execute(query, params).fetchone()
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor '{doctor_id}' not found.",
        )
    return row


@router.delete("/{doctor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_doctor(
    doctor_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> Response:
    """Delete a doctor if they have no associated appointments."""
    try:
        row = conn.execute(
            "DELETE FROM doctors WHERE doctor_id = %s RETURNING doctor_id",
            (doctor_id,),
        ).fetchone()
    except errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete doctor '{doctor_id}' because appointments reference it.",
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor '{doctor_id}' not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
