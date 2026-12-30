# AI Engineer Roadmap

A hands-on portfolio and learning workspace covering Python, SQL, FastAPI, PostgreSQL, and LLM integrations.

## Featured Project: [AtliQ Health API](./atliq-health)

A RESTful clinic operations & analytics API built with **FastAPI** and **PostgreSQL**:
- Full CRUD for **doctors**, **patients**, and **appointments** (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`)
- Three SQL-powered **reporting endpoints**:
  - `GET /reports/appointments-by-day` — daily volume, status breakdown, and completed revenue
  - `GET /reports/busiest-doctors` — doctor rankings with status counts, revenue, and no-show rate
  - `GET /reports/no-shows` — clinic no-show KPIs, lost fees, and paginated appointment details
- Idempotent seed script with **12 doctors, 120 patients, and 1,000 appointments**

### Run AtliQ Health API in 5 Minutes

```bash
git clone https://github.com/parvej-khan-dev/ai-engineer-roadmap.git
cd ai-engineer-roadmap/atliq-health
uv sync
cp .env.example .env         # set DB_PASSWORD
createdb atliqhealth
psql -d atliqhealth -f seed.sql
uv run fastapi dev main.py
```

Then open **http://127.0.0.1:8000/docs** or check `GET /health/db`.

See **[atliq-health/README.md](./atliq-health/README.md)** for full API documentation, sample JSON responses, and the database ER diagram.

---

## Repository Contents

| Folder / File | Description |
| --- | --- |
| [`atliq-health/`](./atliq-health) | Flagship FastAPI + PostgreSQL CRUD & reporting API |
| [`Python Course/`](./Python%20Course) | Python, FastAPI, SQLite, and LLM exercises (includes Feedback Analyzer mini-project) |
| [`sql-tutorials-for-beginners/`](./sql-tutorials-for-beginners) | SQL practice dataset (`movies-db`) |
| `AI_Engineer_Mission_Map_2027.html` | Interactive roadmap tracker |
