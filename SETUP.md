# CampusHub — Installation & Setup Guide

Follow these steps to configure and run CampusHub locally in under five minutes.

---

## 1. Prerequisites

- **Python** 3.10 or higher (`python --version`)
- **MySQL Server** 8.0+ running locally (or accessible over TCP)
- **Git** (optional, for cloning)

---

## 2. Install Dependencies

From the project root directory, create a virtual environment (recommended) and install packages:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## 3. Configure Environment Variables

Copy `.env.example` to `.env` and update values for your local MySQL instance:

```powershell
Copy-Item .env.example .env
```

Example `.env`:

```env
FLASK_SECRET_KEY=replace_with_a_strong_random_secret
PORT=5000
FLASK_DEBUG=true

DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=CampusHub
```

Ensure the target MySQL database exists:

```sql
CREATE DATABASE IF NOT EXISTS CampusHub;
```

---

## 4. Initialize Database Schema & Seed Data

Run the idempotent schema initializer to create all core, student, faculty, admin, and executive governance tables along with realistic institutional sample data:

```powershell
python -m utils.init_schema
```

This creates and seeds:
- Academic departments (`CSE`, `IT`, `ECE`), courses, and subjects (core + CBCS electives)
- Demo user accounts for all 4 roles (`STUDENT`, `FACULTY`, `ADMIN`, `SUPER_HEAD`, password: `test123`)
- Attendance sessions, marks (`cca1`, `cca2`, `cca3`, `midterm`, `final_exam`), fee ledgers, and academic calendars
- Placement drives, library catalog, study materials, notices, leave requests, grievances, budgets, expenses, strategic goals, policies, accreditation records, board meetings, and security telemetry

---

## 5. Run the Application

### Web Portal (Recommended)

```powershell
python app.py
```

Open **http://127.0.0.1:5000** in your browser and select any role portal from the gateway.

### Console Portal (Optional CLI)

```powershell
python main.py
```

---

## 6. Docker Deployment (Recommended for Production)

Build and launch both the Flask + Gunicorn web server and MySQL 8.0 database in isolated containers:

```powershell
docker compose up -d --build
```

The container entrypoint (`utils/docker_boot.py`) automatically waits for MySQL readiness, initializes all database tables and demo seed records on first startup, and serves the application at **http://127.0.0.1:5000**.

To stop the containers:

```powershell
docker compose down
```

---

## 7. Default Demo Credentials

All seeded demo accounts use the password **`test123`**:

- **Student**: `student@campushub.com`
- **Faculty**: `faculty@campushub.com`
- **Administrator**: `admin@campushub.com`
- **Super Head**: `director@campushub.com`
