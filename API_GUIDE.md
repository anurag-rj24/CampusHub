# CampusHub — Route & Endpoint Reference Guide

All routes enforce session authentication and strict role verification via `middlewares/auth_middleware.py` (`login_required(roles=[...])`).

---

## 1. Authentication & Gateway (`routes/auth_routes.py`)

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Redirects authenticated users to their role dashboard or renders role selector |
| `GET` | `/select-role` | Public | Portal selection gateway (Student, Faculty, Admin, Super Head) |
| `GET, POST` | `/login` | Public | Role-matched email/password login with bcrypt verification & audit logging |
| `GET, POST` | `/forgot-password` | Public | Initiates OTP password reset via Email or Student PRN |
| `GET, POST` | `/verify-reset-otp` | Public | Verifies 6-digit reset OTP stored in session |
| `GET, POST` | `/reset-password` | Public | Updates `users.password_hash` after OTP verification |
| `GET` | `/logout` | Authenticated | Logs `LOGOUT` audit event and clears session |

---

## 2. Student Portal (`routes/student_routes.py`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/student/dashboard` | Student KPI overview (attendance, GPA, credits, fee dues, today's classes, notices) |
| `GET` | `/student/profile` | Personal profile, admission info, and verified document vault |
| `POST` | `/student/upload-document` | Upload student identity/academic document to vault |
| `GET` | `/student/attendance` | Subject-wise attendance percentages and exam eligibility status |
| `GET` | `/student/academics` | Semester marks breakdown (CCA 1/2/3, Midterm, Final Exam) and SGPA |
| `GET` | `/student/mooc-quizzes` | MOOC course progress and available subject quizzes |
| `POST` | `/student/take-quiz/<quiz_id>` | Submit quiz attempt and record score |
| `GET` | `/student/fees` | Semester fee ledger, payment modes, and digital receipts |
| `POST` | `/student/pay-fee/<fee_id>` | Record fee settlement transaction |
| `GET` | `/student/schedule` | Weekly timetable, exam schedule, and academic calendar |
| `GET` | `/student/placements` | Active campus drives and application status |
| `POST` | `/student/apply-drive/<drive_id>` | Apply to an eligible placement drive |
| `GET, POST` | `/student/leaves` | Submit and track personal leave requests |
| `GET` | `/student/hall-ticket` | Exam admit card with eligibility verification |
| `GET` | `/student/syllabus` | Unit-wise syllabus coverage tracker |
| `GET, POST` | `/student/library` | Library catalog search, book reservations, and issued book renewals |
| `GET, POST` | `/student/cbcs` | Choice-Based Credit System elective selection |
| `GET, POST` | `/student/support` | Academic grievance and support ticket submission |
| `GET, POST` | `/student/update-request` | Submit profile/record correction request |
| `GET` | `/student/materials` | Browse faculty-published study materials |
| `GET` | `/material/<material_id>` | Interactive study material reader |

---

## 3. Faculty Portal (`routes/faculty_routes.py`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/faculty/dashboard` | Teaching overview, assigned subjects, sessions, live classes, and quizzes |
| `GET` | `/faculty/timetable` | Weekly teaching schedule |
| `GET` | `/faculty/classes` | Assigned subjects with student, quiz, and material counts |
| `GET` | `/faculty/students` | Enrolled student directory with search and marks summary |
| `POST` | `/faculty/students/feedback` | Save mentoring observation to audit log |
| `GET, POST` | `/faculty/attendance` | Conduct class session and mark student attendance |
| `GET, POST` | `/faculty/grading` | Enter/update LCA 1/2/3, Midterm, and Final Exam marks |
| `GET, POST` | `/faculty/quizzes` | Create and schedule subject quizzes |
| `POST` | `/faculty/quizzes/update-status/<quiz_id>` | Update quiz status (`SCHEDULED`, `ACTIVE`, `COMPLETED`) |
| `GET, POST` | `/faculty/online-classes` | Schedule virtual live classes with meeting links |
| `GET, POST` | `/faculty/materials` | Publish lecture notes and study resources |
| `POST` | `/faculty/materials/delete/<material_id>` | Remove uploaded study material |
| `GET` | `/faculty/leaves` | View student leave queue and personal leave status |
| `POST` | `/faculty/apply-leave` | Submit faculty leave application |
| `POST` | `/faculty/review-leave/<leave_id>` | Approve or reject student leave requests |
| `GET` | `/faculty/calendar` | Institutional academic calendar |
| `GET, POST` | `/faculty/announcements` | Publish subject/campus notices |
| `GET, POST` | `/faculty/profile` | View and update faculty profile |
| `GET, POST` | `/faculty/documents` | Faculty credential vault (`GET /document/<doc_id>` viewer) |
| `GET, POST` | `/faculty/support` | Department support task submission |

---

## 4. Administrator Portal (`routes/admin_routes.py`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/admin/dashboard` | Operational control center (students, faculty, alerts, leaves, grievances, drives) |
| `GET, POST` | `/admin/students` | Enroll students, filter by dept/status, inspect profiles, edit or toggle status |
| `GET, POST` | `/admin/faculty` | Onboard faculty, manage designations/salaries, allocate subjects, toggle status |
| `GET, POST` | `/admin/users` | Create accounts and toggle active/inactive user status |
| `GET, POST` | `/admin/departments` | Create/update departments and assign HODs |
| `GET, POST` | `/admin/academics` | Manage degree courses and subjects |
| `GET` | `/admin/attendance` | Campus-wide attendance monitoring & `<75%` risk alerts |
| `GET, POST` | `/admin/timetable` | Master weekly timetable scheduling and room allocation |
| `GET, POST` | `/admin/examinations` | Exam schedule creation, marks monitoring, and result publishing toggle |
| `GET` | `/admin/reports` | Department strength and attendance compliance reports |
| `GET` | `/admin/leaves` | Centralized student & faculty leave approval desk |
| `GET, POST` | `/admin/notices` | Publish campus announcements |
| `GET` | `/admin/grievances` | Triage, assign departments/officers, and resolve grievances |
| `GET, POST` | `/admin/placements` | Create and monitor corporate recruitment drives |
| `GET` | `/admin/activity-logs` | Filtered system activity ledger with CSV export |
| `GET, POST` | `/admin/settings` | Configure academic year, semester, attendance threshold, and access policies |

---

## 5. Super Head Executive Portal (`routes/super_head_routes.py`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/super-head/dashboard` | Executive KPI Hub aggregating academics, placements, finance, approvals & security |
| `GET` | `/super-head/performance` | Department rankings, subject trends, placement conversions & yearly growth |
| `GET` | `/super-head/departments` | Read-only executive comparison across departments, HODs & FY budgets |
| `GET, POST` | `/super-head/admins` | Appoint and govern Administrator accounts |
| `GET, POST` | `/super-head/approvals` | Decide department/budget/policy proposals and escalated leaves |
| `GET, POST` | `/super-head/strategic-planning` | Define and track institutional strategic goals & milestones |
| `GET, POST` | `/super-head/policies` | Publish and govern institutional policy versions |
| `GET, POST` | `/super-head/accreditation` | Track NAAC, NBA, NIRF, and ISO 21001 compliance readiness |
| `GET, POST` | `/super-head/meetings` | Schedule Board/Council meetings and record minutes & action items |
| `GET` | `/super-head/finance` | Live fee collection, outstanding dues, payroll, and expense overview |
| `GET, POST` | `/super-head/budget` | Department budget allocation and expenditure ledger |
| `GET` | `/super-head/audit-logs` | Filtered immutable audit trail |
| `GET` | `/super-head/security` | Failed/suspicious login telemetry, inactive admin watchlist & incident resolution |
| `GET` | `/super-head/diagnostics` | Dynamic MySQL table row scan, FK constraint count & latency check |

---

## 6. Shared Campus Services (`routes/campus_routes.py`)

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET, POST` | `/lost-found` | All Authenticated | Report and search lost/found campus items |
| `POST` | `/lost-found/update-status/<item_id>` | All Authenticated | Update custody or claimed status of an item |
