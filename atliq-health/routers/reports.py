from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
import psycopg
from psycopg import sql

from db import get_db
from schemas import (
    AppointmentsByDayItem,
    AppointmentStatus,
    BusiestDoctorItem,
    NoShowReportResponse,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date must be less than or equal to end_date.",
        )


def _appointment_conditions(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    doctor_id: str | None = None,
    patient_id: str | None = None,
    status_filter: AppointmentStatus | None = None,
    table_alias: str | None = None,
) -> tuple[list[sql.Composable], list]:
    prefix = f"{table_alias}." if table_alias else ""
    conditions: list[sql.Composable] = []
    params: list = []

    if start_date is not None:
        conditions.append(sql.SQL(f"{prefix}appointment_date >= %s"))
        params.append(start_date)
    if end_date is not None:
        conditions.append(sql.SQL(f"{prefix}appointment_date <= %s"))
        params.append(end_date)
    if doctor_id is not None:
        conditions.append(sql.SQL(f"{prefix}doctor_id = %s"))
        params.append(doctor_id)
    if patient_id is not None:
        conditions.append(sql.SQL(f"{prefix}patient_id = %s"))
        params.append(patient_id)
    if status_filter is not None:
        conditions.append(sql.SQL(f"{prefix}status = %s"))
        params.append(status_filter)

    return conditions, params


@router.get("/appointments-by-day", response_model=list[AppointmentsByDayItem])
def appointments_by_day(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    doctor_id: str | None = Query(default=None),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    conn: psycopg.Connection = Depends(get_db),
) -> list[dict]:
    """Return daily appointment counts broken down by status and completed revenue."""
    _validate_date_range(start_date, end_date)
    conditions, params = _appointment_conditions(
        start_date=start_date,
        end_date=end_date,
        doctor_id=doctor_id,
        status_filter=status_filter,
    )

    query = sql.SQL(
        """
        SELECT
            appointment_date,
            COUNT(*) AS total_appointments,
            COUNT(*) FILTER (WHERE status = 'scheduled') AS scheduled,
            COUNT(*) FILTER (WHERE status = 'completed') AS completed,
            COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled,
            COUNT(*) FILTER (WHERE status = 'no_show') AS no_show,
            COALESCE(SUM(fee) FILTER (WHERE status = 'completed'), 0) AS completed_revenue
        FROM appointments
        """
    )
    if conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)
    query += sql.SQL(" GROUP BY appointment_date ORDER BY appointment_date ASC")

    return conn.execute(query, params).fetchall()


@router.get("/busiest-doctors", response_model=list[BusiestDoctorItem])
def busiest_doctors(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    specialty: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    conn: psycopg.Connection = Depends(get_db),
) -> list[dict]:
    """Return doctors ranked by appointment volume with status breakdown and revenue."""
    _validate_date_range(start_date, end_date)
    join_conditions, join_params = _appointment_conditions(
        start_date=start_date,
        end_date=end_date,
        table_alias="a",
    )

    where_conditions: list[sql.Composable] = []
    where_params: list = []
    if specialty is not None:
        where_conditions.append(sql.SQL("LOWER(d.specialty) = LOWER(%s)"))
        where_params.append(specialty)

    join_sql = sql.SQL("a.doctor_id = d.doctor_id")
    if join_conditions:
        join_sql += sql.SQL(" AND ") + sql.SQL(" AND ").join(join_conditions)

    query = sql.SQL(
        """
        SELECT
            d.doctor_id,
            d.name,
            d.specialty,
            COUNT(a.appointment_id) AS total_appointments,
            COUNT(a.appointment_id) FILTER (WHERE a.status = 'completed') AS completed,
            COUNT(a.appointment_id) FILTER (WHERE a.status = 'scheduled') AS scheduled,
            COUNT(a.appointment_id) FILTER (WHERE a.status = 'cancelled') AS cancelled,
            COUNT(a.appointment_id) FILTER (WHERE a.status = 'no_show') AS no_show,
            COALESCE(SUM(a.fee) FILTER (WHERE a.status = 'completed'), 0) AS completed_revenue,
            CASE
                WHEN COUNT(a.appointment_id) = 0 THEN 0.0
                ELSE ROUND(
                    100.0 * COUNT(a.appointment_id) FILTER (WHERE a.status = 'no_show')
                    / COUNT(a.appointment_id),
                    2
                )
            END AS no_show_rate
        FROM doctors d
        LEFT JOIN appointments a ON {join_cond}
        """
    ).format(join_cond=join_sql)

    if where_conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(where_conditions)

    query += sql.SQL(
        """
        GROUP BY d.doctor_id, d.name, d.specialty
        ORDER BY total_appointments DESC, completed DESC, d.doctor_id ASC
        LIMIT %s
        """
    )

    params = [*join_params, *where_params, limit]
    return conn.execute(query, params).fetchall()


@router.get("/no-shows", response_model=NoShowReportResponse)
def no_shows_report(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    doctor_id: str | None = Query(default=None),
    patient_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    conn: psycopg.Connection = Depends(get_db),
) -> dict:
    """Return no-show summary metrics and paginated no-show appointment details."""
    _validate_date_range(start_date, end_date)
    conditions, params = _appointment_conditions(
        start_date=start_date,
        end_date=end_date,
        doctor_id=doctor_id,
        patient_id=patient_id,
        table_alias="a",
    )

    where_sql = sql.SQL("")
    if conditions:
        where_sql = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)

    summary_query = sql.SQL(
        """
        SELECT
            COUNT(*) AS total_appointments,
            COUNT(*) FILTER (WHERE a.status = 'no_show') AS no_show_count,
            CASE
                WHEN COUNT(*) = 0 THEN 0.0
                ELSE ROUND(
                    100.0 * COUNT(*) FILTER (WHERE a.status = 'no_show') / COUNT(*),
                    2
                )
            END AS no_show_rate,
            COALESCE(SUM(a.fee) FILTER (WHERE a.status = 'no_show'), 0) AS lost_fee_total
        FROM appointments a
        """
    ) + where_sql
    summary = conn.execute(summary_query, params).fetchone()

    detail_conditions = [*conditions, sql.SQL("a.status = 'no_show'")]
    detail_query = (
        sql.SQL(
            """
            SELECT
                a.appointment_id,
                a.appointment_date,
                a.patient_id,
                p.name AS patient_name,
                a.doctor_id,
                d.name AS doctor_name,
                d.specialty,
                a.fee
            FROM appointments a
            JOIN patients p ON p.patient_id = a.patient_id
            JOIN doctors d ON d.doctor_id = a.doctor_id
            WHERE
            """
        )
        + sql.SQL(" AND ").join(detail_conditions)
        + sql.SQL(" ORDER BY a.appointment_date DESC, a.appointment_id ASC LIMIT %s OFFSET %s")
    )
    appointments = conn.execute(detail_query, [*params, limit, offset]).fetchall()

    return {
        **summary,
        "appointments": appointments,
    }
