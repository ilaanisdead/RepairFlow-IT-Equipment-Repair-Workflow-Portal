# RepairFlow — IT & Equipment Repair Workflow Portal

A full-stack service and repair workflow management portal built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0**, **Angular (Standalone + Signals)**, and **Docker**.

Designed for repair workshops, electronics service centers, and field-maintenance teams to replace paper logs with role-based job tracking, deposit/balance accounting (UGX), and immutable audit trails.

## Key Features
- **Role-Based Access Control (JWT RBAC):**
  - **Client:** Submits repair tickets from home or walk-in intake and tracks live repair progress on their own devices.
  - **Admin (Shop Manager):** Views all workshop jobs, creates walk-in tickets, assigns technicians, updates cost estimates/deposits, and closes jobs (`delivered`/`cancelled`) upon final payment.
  - **Technician:** Views only jobs assigned to them, logs diagnostic findings, updates repair states (`diagnosing` → `awaiting_parts` → `repaired`), and is restricted from closing/releasing unpaid devices.
- **Immutable Audit Trail (`JobLog`):** Every ticket creation, technician assignment, and status transition records the actor, previous/new status, timestamp, and work note.
- **Automated Test Suite (`pytest`):** End-to-end API tests covering authentication, role permission boundaries (`401`/`403`), and state transitions using an isolated in-memory SQLite test database.

## Tech Stack
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, PyJWT, Passlib (`bcrypt`)
- **Database:** PostgreSQL 16 (containerized with persistent volume)
- **Frontend:** Angular (Standalone Components, Signals, Functional HTTP JWT Interceptor)
- **DevOps & Testing:** Docker, Docker Compose, `pytest`, `httpx`

## Quick Start

### 1. Start Backend & PostgreSQL (Docker)
```bash
docker compose up --build -d
```
- Interactive Swagger API Docs: `http://localhost:8001/docs`

### 2. Run Automated Tests (`pytest`)
```bash
docker compose exec api pytest -v
```

### 3. Start Angular Frontend
```bash
cd frontend
npm install
ng serve
```
- Open `http://localhost:4200`
