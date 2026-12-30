# AtliQ Health API

A RESTful clinic operations and analytics API built with **FastAPI** and **PostgreSQL**. It provides full CRUD management for doctors, patients, and appointments alongside three SQL-powered reporting endpoints (`appointments-by-day`, `busiest-doctors`, and `no-shows`).

## Features

- **Full CRUD REST API** for `doctors`, `patients`, and `appointments` with `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` endpoints
- **Operational Reports API** with date-range, doctor, patient, specialty, and status filtering
- **PostgreSQL-first design** using parameterized `psycopg` 3 queries, `COUNT(*) FILTER`, `LEFT JOIN` aggregations, foreign-key/check constraints, and sequence-backed IDs (`D100+`, `P1000+`, `APT-10001+`)
- **Strict request/response validation** via Pydantic v2 with automatic OpenAPI/Swagger documentation
- **Idempotent seed script** (`seed.sql`) with 12 doctors, 120 patients, and 1,000 appointments (`2026-10-01` to `2026-12-10`)

## Tech Stack

- **Python** 3.13+
- **FastAPI** (with interactive Swagger UI & ReDoc)
- **PostgreSQL**
- **psycopg 3** (`psycopg[binary]`)
- **Pydantic v2**
- **uv** for fast dependency management

---

## Run Locally in 5 Minutes

### Prerequisites

- [Python 3.13+](https://www.python.org/downloads/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- [PostgreSQL](https://www.postgresql.org/download/) running locally (with `createdb` and `psql` on your `PATH`)

### 1. Clone and install dependencies

```bash
git clone https://github.com/parvej-khan-dev/ai-engineer-roadmap.git
cd ai-engineer-roadmap/atliq-health
uv sync
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` with your local PostgreSQL credentials:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=atliqhealth
DB_USER=postgres
DB_PASSWORD=your_password_here
```

### 3. Create the database and load seed data

```bash
createdb atliqhealth
psql -d atliqhealth -f seed.sql
```

> `seed.sql` is safe to re-run — it uses `CREATE TABLE IF NOT EXISTS`, `ON CONFLICT DO NOTHING`, and syncs the ID sequences (`doctor_id_seq`, `patient_id_seq`, `appointment_id_seq`).

### 4. Start the API server

```bash
uv run fastapi dev main.py
```

### 5. Verify it works

Open **http://127.0.0.1:8000/docs** for the interactive Swagger UI, or run:

```bash
curl http://127.0.0.1:8000/health/db
# {"status":"ok","database":"connected"}
```

---

## API Overview

### Health

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Basic service liveness check |
| `GET` | `/health/db` | Verifies PostgreSQL connectivity (`503` on failure) |

### CRUD Resources

| Resource | Endpoints | List Filters |
| --- | --- | --- |
| **Doctors** | `GET /doctors`, `GET /doctors/{doctor_id}`, `POST /doctors`, `PUT /doctors/{doctor_id}`, `PATCH /doctors/{doctor_id}`, `DELETE /doctors/{doctor_id}` | `specialty`, `limit`, `offset` |
| **Patients** | `GET /patients`, `GET /patients/{patient_id}`, `POST /patients`, `PUT /patients/{patient_id}`, `PATCH /patients/{patient_id}`, `DELETE /patients/{patient_id}` | `plan` (`standard` \| `premium`), `city`, `limit`, `offset` |
| **Appointments** | `GET /appointments`, `GET /appointments/{appointment_id}`, `POST /appointments`, `PUT /appointments/{appointment_id}`, `PATCH /appointments/{appointment_id}`, `DELETE /appointments/{appointment_id}` | `patient_id`, `doctor_id`, `status`, `appointment_date`, `limit`, `offset` |

### Reports

| Method | Path | Query Parameters | Description |
| --- | --- | --- | --- |
| `GET` | `/reports/appointments-by-day` | `start_date`, `end_date`, `doctor_id`, `status` | Daily appointment volume broken down by status plus `completed_revenue` |
| `GET` | `/reports/busiest-doctors` | `start_date`, `end_date`, `specialty`, `limit` (1–100, default `10`) | Doctors ranked by total appointments with status counts, `completed_revenue`, and `no_show_rate` (%) |
| `GET` | `/reports/no-shows` | `start_date`, `end_date`, `doctor_id`, `patient_id`, `limit` (1–500, default `100`), `offset` | Summary KPIs (`total_appointments`, `no_show_count`, `no_show_rate`, `lost_fee_total`) and paginated no-show appointment details |

---

## Try the Report Endpoints

### 1. Appointments by Day

```bash
curl "http://127.0.0.1:8000/reports/appointments-by-day?start_date=2026-10-01&end_date=2026-10-02"
```

```json
[
  {
    "appointment_date": "2026-10-01",
    "total_appointments": 17,
    "scheduled": 2,
    "completed": 12,
    "cancelled": 2,
    "no_show": 1,
    "completed_revenue": 11000
  }
]
```

### 2. Busiest Doctors

```bash
curl "http://127.0.0.1:8000/reports/busiest-doctors?limit=3"
```

```json
[
  {
    "doctor_id": "D108",
    "name": "Dr. Nisha Bhatt",
    "specialty": "Ophthalmology",
    "total_appointments": 263,
    "completed": 195,
    "scheduled": 19,
    "cancelled": 22,
    "no_show": 27,
    "completed_revenue": 156000,
    "no_show_rate": 10.27
  }
]
```

### 3. No-Shows Report

```bash
curl "http://127.0.0.1:8000/reports/no-shows?limit=1"
```

```json
{
  "total_appointments": 1000,
  "no_show_count": 93,
  "no_show_rate": 9.3,
  "lost_fee_total": 84000,
  "appointments": [
    {
      "appointment_id": "APT-10989",
      "appointment_date": "2026-12-10",
      "patient_id": "P1002",
      "patient_name": "Ananya Iyer",
      "doctor_id": "D108",
      "doctor_name": "Dr. Nisha Bhatt",
      "specialty": "Ophthalmology",
      "fee": 800
    }
  ]
}
```

---

## Database Schema

```mermaid
erDiagram
    doctors {
        varchar doctor_id PK "Auto: D100+"
        varchar name
        varchar specialty
        integer fee "CHECK >= 0"
    }
    patients {
        varchar patient_id PK "Auto: P1000+"
        varchar name
        varchar plan "standard | premium"
        varchar city
    }
    appointments {
        varchar appointment_id PK "Auto: APT-10001+"
        varchar patient_id FK
        varchar doctor_id FK
        date appointment_date
        integer fee "CHECK >= 0"
        varchar status "scheduled | completed | cancelled | no_show"
    }
    doctors ||--o{ appointments : handles
    patients ||--o{ appointments : books
```

## Error Handling

- `400 Bad Request` — invalid date range (`start_date > end_date`), empty/null `PATCH` payload, foreign-key or check-constraint violations
- `404 Not Found` — requested record ID does not exist
- `409 Conflict` — deleting a doctor/patient with existing appointments or ID collision
- `503 Service Unavailable` — database connectivity failure on `/health/db`

## Project Structure

```text
atliq-health/
├── main.py                  # FastAPI app entry point & health endpoints
├── db.py                    # PostgreSQL config & request-scoped connection dependency
├── schemas.py               # Pydantic v2 request/response models
├── routers/
│   ├── doctors.py           # Doctor CRUD routes
│   ├── patients.py          # Patient CRUD routes
│   ├── appointments.py      # Appointment CRUD routes
│   └── reports.py           # Analytics report routes
├── seed.sql                 # Idempotent schema, seed data (1,000 appointments), and sequences
├── .env.example             # Environment variable template
├── pyproject.toml           # Project metadata & dependencies
└── uv.lock                  # Locked dependency versions
```
