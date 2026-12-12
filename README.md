# CampusHub — University ERP & Academic Governance Portal

A role-based University ERP web platform built with **Python, Flask, and MySQL** for academic, administrative, and executive operations.

---

## Project Overview

CampusHub centralizes fragmented university workflows into four role-based portals:

- **Students:** Track attendance, marks, hall tickets, fee receipts, timetables, CBCS electives, library records, and placements.
- **Faculty:** Manage assigned courses, mark daily attendance, grade LCA/exams, publish quizzes/materials, and review leaves.
- **Administrators:** Handle enrollments, faculty allocation, departments, attendance shortages, timetables, exams, grievances, and drives.
- **Super Head:** Monitor institution KPIs, executive approvals, strategy, policies, NAAC/NBA readiness, finance, and security.

---

## Architecture

CampusHub follows a **Modular Layered Architecture**:

1. **Entrypoint (`app.py`):** Initializes Flask, global template context processors, error handlers, and route blueprints.
2. **Configuration (`configs/`):** Loads environment-based MySQL connection settings (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`).
3. **Middlewares (`middlewares/`):** Enforces session RBAC (`login_required`), audit logging (`log_audit`), and `404`/`500` error handling.
4. **Routes (`routes/`):** Separates endpoints by portal (`auth`, `student`, `faculty`, `admin`, `super_head`, `campus`).
5. **Models & Services (`models/`, `services/`):** Encapsulates domain entities and reusable business/audit queries for web and CLI (`main.py`).
6. **Utilities (`utils/`):** Provides schema seeding (`init_schema.py`), `bcrypt` hashing, validators, analytics, and CSV export.

### Directory Structure

```text
CampusHub/
├── app.py                      # Flask application factory & entrypoint
├── main.py                     # Console portal entrypoint
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variable template
├── README.md                   # Project overview & architecture
├── SETUP.md                    # Local installation & database setup guide
├── API_GUIDE.md                # Portal route & endpoint reference
├── configs/
│   └── database.py             # Environment-aware MySQL connection config
├── middlewares/
│   ├── auth_middleware.py      # RBAC decorator, context processor & audit helper
│   └── error_middleware.py     # Global 404/500 handlers
├── routes/
│   ├── auth_routes.py          # Gateway, login, OTP password reset, logout
│   ├── student_routes.py       # Student academic, fee, library & placement routes
│   ├── faculty_routes.py       # Faculty teaching, attendance, grading & material routes
│   ├── admin_routes.py         # Admin operations, monitoring, approvals & settings
│   ├── super_head_routes.py    # Executive KPIs, strategy, finance, compliance & security
│   └── campus_routes.py        # Shared Lost & Found repository
├── models/                     # Domain entity classes
├── services/                   # Reusable business & audit services
├── database/                   # Connection bridge & reference SQL schema
├── utils/                      # Schema initializer, seeders, bcrypt, validators, CSV
├── templates/                  # Jinja2 UI views grouped by portal role
└── static/                     # CSS themes (dark/light) & client-side JavaScript
```

### Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    USERS ||--o| STUDENT : "has profile"
    USERS ||--o| FACULTY : "has profile"
    USERS ||--o| ADMIN : "has profile"
    USERS ||--o| SUPER_HEAD : "has profile"
    USERS ||--o{ AUDIT_LOG : "generates"
    USERS ||--o{ LEAVE_REQUEST : "submits"

    DEPARTMENT ||--o{ STUDENT : "enrolls"
    DEPARTMENT ||--o{ FACULTY : "employs"
    DEPARTMENT ||--o{ COURSE : "offers"
    DEPARTMENT ||--o{ SUBJECT : "teaches"
    DEPARTMENT ||--o{ DEPARTMENT_BUDGET : "allocates"

    STUDENT ||--o{ ATTENDANCE : "records"
    STUDENT ||--o{ MARKS : "receives"
    STUDENT ||--o{ STUDENT_FEE : "billed"
    STUDENT ||--o{ STUDENT_APPLICATION : "applies"

    COMPANY ||--o{ DRIVE : "hosts"
    DRIVE ||--o{ STUDENT_APPLICATION : "receives"
```

### Request Flow Architecture

```mermaid
classDiagram
    class AppEntrypoint {
        +create_app()
    }
    class AuthMiddleware {
        +login_required(roles)
        +inject_global_data()
        +log_audit(user_id, action, table, record_id, desc)
    }
    class RouteModules {
        +register_auth_routes(app)
        +register_student_routes(app)
        +register_faculty_routes(app)
        +register_admin_routes(app)
        +register_super_head_routes(app)
        +register_campus_routes(app)
    }
    class DatabaseConfig {
        +get_db_config()
        +get_db()
    }
    class AuditService {
        +log_action(...)
    }

    AppEntrypoint --> AuthMiddleware : registers
    AppEntrypoint --> RouteModules : mounts
    RouteModules --> AuthMiddleware : enforces RBAC
    RouteModules --> DatabaseConfig : queries MySQL
    AuthMiddleware --> AuditService : persists trail
```

---

## Technology Stack

- **Backend:** Python 3.12+, Flask 3.0.3, Gunicorn 23.0.0
- **Database:** MySQL 8.0 with InnoDB and parameterized queries (`mysql-connector-python`)
- **Security:** Salted `bcrypt` hashing, role-locked sessions, and audit/security event logging
- **Frontend:** Jinja2 templates, Chart.js analytics, Dark/Light themes, and CSV export
- **Deployment:** Docker (`Dockerfile`), Docker Compose (`docker-compose.yml`), and PaaS `Procfile`

---

## Deployment

- **Docker Compose (`campushub-web` + `campushub-mysql`):** Run `docker compose up -d --build` (auto-initializes MySQL via `utils/docker_boot.py` on port `5000`).
- **Cloud / PaaS (`Procfile`):** Runs `gunicorn app:app` with `DATABASE_URL` or `MYSQL_URL` support in `configs/database.py` (Render, Railway, Fly.io).

---

## Documentation & Setup

- **[Installation & Setup Guide](./SETUP.md):** Local prerequisites, `.env` setup, MySQL initialization, and running the server.
- **[Route & Endpoint Reference](./API_GUIDE.md):** Complete route breakdown for Auth, Student, Faculty, Admin, and Super Head portals.

### Demo Accounts (Seeded Password: `test123`)

| Role | Email | Portal Scope |
| :--- | :--- | :--- |
| **Student** | `student@campushub.com` | Attendance, Marks, Fees, CBCS, Library, Placements, Leaves |
| **Faculty** | `faculty@campushub.com` | Timetable, Attendance Marking, LCA 1/2/3 Grading, Quizzes, Materials |
| **Admin** | `admin@campushub.com` | Student/Faculty/Dept Ops, Attendance Monitor, Timetable, Exams, Leaves |
| **Super Head** | `director@campushub.com` | Executive KPIs, Approvals, Strategy, Policy, NAAC/NBA, Finance, Security |
