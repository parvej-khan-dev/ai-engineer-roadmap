from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import psycopg
from psycopg import errors, sql

from db import get_db
from schemas import PatientCreate, PatientPatch, PatientPlan, PatientResponse, PatientUpdate

router = APIRouter(prefix="/patients", tags=["patients"])

_UPDATABLE_FIELDS = ("name", "plan", "city")


@router.get("", response_model=list[PatientResponse])
def list_patients(
    plan: PatientPlan | None = Query(default=None),
    city: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    conn: psycopg.Connection = Depends(get_db),
) -> list[dict]:
    """Return patients, optionally filtered by plan or city."""
    conditions: list[sql.Composable] = []
    params: list = []

    if plan is not None:
        conditions.append(sql.SQL("plan = %s"))
        params.append(plan)
    if city is not None:
        conditions.append(sql.SQL("LOWER(city) = LOWER(%s)"))
        params.append(city)

    query = sql.SQL("SELECT patient_id, name, plan, city FROM patients")
    if conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)
    query += sql.SQL(" ORDER BY patient_id LIMIT %s OFFSET %s")
    params.extend([limit, offset])

    return conn.execute(query, params).fetchall()


@router.get("/{patient_id}", response_model=PatientResponse)
def get_patient(
    patient_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Return a single patient by ID."""
    row = conn.execute(
        "SELECT patient_id, name, plan, city FROM patients WHERE patient_id = %s",
        (patient_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient '{patient_id}' not found.",
        )
    return row


@router.post("", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Create a new patient with an auto-generated patient_id."""
    try:
        return conn.execute(
            """
            INSERT INTO patients (name, plan, city)
            VALUES (%s, %s, %s)
            RETURNING patient_id, name, plan, city
            """,
            (payload.name, payload.plan, payload.city),
        ).fetchone()
    except errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Generated patient_id conflicted with an existing record.",
        ) from exc
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc


@router.put("/{patient_id}", response_model=PatientResponse)
def update_patient(
    patient_id: str,
    payload: PatientUpdate,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Replace all mutable fields of an existing patient."""
    try:
        row = conn.execute(
            """
            UPDATE patients
            SET name = %s, plan = %s, city = %s
            WHERE patient_id = %s
            RETURNING patient_id, name, plan, city
            """,
            (payload.name, payload.plan, payload.city, patient_id),
        ).fetchone()
    except (errors.CheckViolation, errors.DataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc.diag.message_primary or exc),
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient '{patient_id}' not found.",
        )
    return row


@router.patch("/{patient_id}", response_model=PatientResponse)
def patch_patient(
    patient_id: str,
    payload: PatientPatch,
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Partially update an existing patient."""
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
    params.append(patient_id)

    query = sql.SQL(
        "UPDATE patients SET {} WHERE patient_id = %s RETURNING patient_id, name, plan, city"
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
            detail=f"Patient '{patient_id}' not found.",
        )
    return row


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_patient(
    patient_id: str,
    conn: psycopg.Connection = Depends(get_db),
) -> Response:
    """Delete a patient if they have no associated appointments."""
    try:
        row = conn.execute(
            "DELETE FROM patients WHERE patient_id = %s RETURNING patient_id",
            (patient_id,),
        ).fetchone()
    except errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete patient '{patient_id}' because appointments reference it.",
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient '{patient_id}' not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
