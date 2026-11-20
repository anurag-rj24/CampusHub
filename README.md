# CampusHub — University ERP & Academic Governance Portal

A role-based University Enterprise Resource Planning (ERP) web platform built with **Python, Flask, and MySQL**. CampusHub unifies academic operations, student self-service, faculty teaching workflows, institutional administration, and executive oversight under strict role-based access control.

---

## Project Overview (For Non-Technical Readers)

Universities commonly juggle disconnected spreadsheets and portals for attendance, internal marks, fee receipts, leave approvals, placement drives, and compliance tracking. CampusHub replaces these fragmented workflows with a single, centralized system tailored to four distinct institutional roles:

- **Students** view attendance percentages, LCA/mid-term/end-term marks, exam hall tickets, fee payment receipts, class timetables, CBCS electives, digital library records, study materials, and placement eligibility.
- **Faculty** manage assigned courses, record daily lecture/lab attendance, enter LCA 1/2/3 and exam marks, publish quizzes and study materials, schedule online live classes, and review student leave requests.
- **Administrators** run day-to-day campus operations: student enrollment, faculty onboarding and subject allocation, department/HOD management, campus-wide attendance shortage monitoring, master timetables, examination schedules, centralized leave approvals, grievance triage, placement drives, and system settings.
- **Super Head (Executive Leadership)** oversees institution-wide KPIs without daily operational clutter: department performance benchmarks, executive proposal approvals, strategic goals, institutional policies, NAAC/NBA accreditation readiness, board meeting minutes, live fee/payroll/budget oversight, and security risk monitoring.

---

## Architecture (For Technical Reviewers)

CampusHub follows a **Modular Layered Architecture** separating HTTP routing, access-control middleware, domain models, business services, database configuration, and presentation templates:

1. **Application Entrypoint (`app.py`)**: Initializes the Flask application, registers global context processors, error handlers, and modular route groups.
2. **Configuration (`configs/`)**: Centralizes environment-driven database connection settings (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`).
3. **Middlewares (`middlewares/`)**: Enforces session authentication and strict role authorization (`login_required`), injects template globals, hooks audit logging (`log_audit`), and handles `404`/`500` responses.
4. **Routes (`routes/`)**: Domain-separated route modules (`auth_routes`, `student_routes`, `faculty_routes`, `admin_routes`, `super_head_routes`, `campus_routes`).
5. **Models & Services (`models/`, `services/`)**: Object-oriented entity definitions and reusable database query/audit services shared across web and console (`main.py`) entrypoints.
6. **Utilities (`utils/`)**: Idempotent MySQL schema bootstrapper and seeder (`init_schema.py`, `expand_database.py`), bcrypt password hashing (`password.py`), input validation (`validators.py`), analytics (`analytics.py`), and CSV export (`export_helper.py`).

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

- **Backend**: Python 3.12+, Flask 3.0.3, Gunicorn 23.0.0
- **Database**: MySQL 8.0 (InnoDB, parameterized SQL via `mysql-connector-python`)
- **Security**: Salted `bcrypt` password hashing, role-locked session authentication, immutable audit & security event logging
- **Frontend**: Server-rendered Jinja2 templates, Chart.js analytics, responsive Dark/Light theme CSS, and CSV export utilities
- **Containerization & Deployment**: Docker (`Dockerfile`), Docker Compose (`docker-compose.yml`), and PaaS `Procfile`

---

## Deployment (Docker & Cloud-Ready)

CampusHub is containerized and ready for single-command local or cloud deployment:

- **Docker Compose (`campushub-web` + `campushub-mysql`)**:
  ```powershell
  docker compose up -d --build
  ```
  `utils/docker_boot.py` waits for MySQL health, initializes the database schema and seed records automatically on first startup, and launches Gunicorn on port `5000`.
- **Cloud / PaaS Ready (`Procfile`)**: Supports `gunicorn app:app` and `DATABASE_URL` / `MYSQL_URL` environment configuration in `configs/database.py` for Render, Railway, Fly.io, or VPS deployments.

---

## Documentation & Setup

- **[Installation & Setup Guide](./SETUP.md)** — Prerequisites, `.env` configuration, MySQL schema initialization, and running the server locally.
- **[Route & Endpoint Reference](./API_GUIDE.md)** — Complete breakdown of authentication, Student, Faculty, Admin, and Super Head routes.

### Demo Accounts (Seeded Password: `test123`)

| Role | Email | Portal Scope |
| :--- | :--- | :--- |
| **Student** | `student@campushub.com` | Attendance, Marks, Fees, CBCS, Library, Placements, Leaves |
| **Faculty** | `faculty@campushub.com` | Timetable, Attendance Marking, LCA 1/2/3 Grading, Quizzes, Materials |
| **Admin** | `admin@campushub.com` | Student/Faculty/Dept Ops, Attendance Monitor, Timetable, Exams, Leaves |
| **Super Head** | `director@campushub.com` | Executive KPIs, Approvals, Strategy, Policy, NAAC/NBA, Finance, Security |
