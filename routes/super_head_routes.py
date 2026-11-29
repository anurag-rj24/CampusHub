import datetime
import time
from flask import render_template, request, redirect, url_for, session, flash
from configs.database import get_db
from utils.db_helpers import fetch_departments
from middlewares.auth_middleware import login_required, log_audit
from utils.password import hash_password


def register_super_head_routes(app):
    @app.route('/super-head')
    @app.route('/super-head/dashboard')
    @login_required(['SUPER_HEAD'])
    def super_head_dashboard():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS total FROM users WHERE status = 'ACTIVE'")
        total_active_users = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM student WHERE student_status = 'ACTIVE'")
        total_students = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM faculty WHERE status = 'ACTIVE'")
        total_faculty = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM admin WHERE status = 'ACTIVE'")
        total_admins = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM department")
        total_depts = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM drive")
        total_drives = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM student_application WHERE status = 'SELECTED'")
        total_placed = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1) AS avg_att
            FROM attendance a
        """)
        att_row = cursor.fetchone()
        campus_att_pct = float(att_row["avg_att"] or 0.0)

        cursor.execute("SELECT ROUND(AVG(total_marks), 1) AS avg_exam FROM marks")
        exam_row = cursor.fetchone()
        campus_avg_marks = float(exam_row["avg_exam"] or 0.0)

        cursor.execute("SELECT COUNT(*) AS cnt FROM executive_approval WHERE status = 'PENDING'")
        pending_exec_approvals = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM leave_request WHERE curr_status IN ('INITIAL_STAGE', 'PROCESSING')")
        pending_leave_escalations = cursor.fetchone()["cnt"]
        total_pending_approvals = pending_exec_approvals + pending_leave_escalations

        cursor.execute("SELECT COUNT(*) AS cnt FROM security_event WHERE resolved = FALSE")
        unresolved_security_alerts = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COALESCE(SUM(paid_amount), 0) AS fee_collected, COALESCE(SUM(due_amount), 0) AS fee_due FROM student_fee")
        fee_snap = cursor.fetchone()
        fee_collected = float(fee_snap["fee_collected"] or 0.0)
        fee_due = float(fee_snap["fee_due"] or 0.0)

        cursor.execute("SELECT COALESCE(SUM(amount), 0) AS total_spent FROM institutional_expense WHERE financial_year = '2026-27'")
        fy_expense = float(cursor.fetchone()["total_spent"] or 0.0)

        cursor.execute("""
            SELECT d.department_id, d.department_name, d.department_code,
                   CONCAT(hu.first_name, ' ', hu.last_name) AS hod_name,
                   COUNT(DISTINCT s.student_id) AS student_count,
                   COUNT(DISTINCT f.faculty_id) AS faculty_count,
                   COALESCE((
                       SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1)
                       FROM attendance a
                       JOIN student st ON a.student_id = st.student_id
                       WHERE st.department_id = d.department_id
                   ), 0.0) AS attendance_pct,
                   COALESCE((
                       SELECT ROUND(AVG(m.total_marks), 1)
                       FROM marks m
                       JOIN student st ON m.student_id = st.student_id
                       WHERE st.department_id = d.department_id
                   ), 0.0) AS avg_marks,
                   COALESCE((
                       SELECT db.allocated_amount
                       FROM department_budget db
                       WHERE db.department_id = d.department_id AND db.financial_year = '2026-27'
                       LIMIT 1
                   ), 0.0) AS allocated_budget
            FROM department d
            LEFT JOIN faculty hf ON d.hod_faculty_id = hf.faculty_id
            LEFT JOIN users hu ON hf.user_id = hu.user_id
            LEFT JOIN student s ON d.department_id = s.department_id AND s.student_status = 'ACTIVE'
            LEFT JOIN faculty f ON d.department_id = f.department_id AND f.status = 'ACTIVE'
            GROUP BY d.department_id, d.department_name, d.department_code, hu.first_name, hu.last_name
            ORDER BY avg_marks DESC, student_count DESC
        """)
        dept_stats = cursor.fetchall()
        for ds in dept_stats:
            ds['attendance_pct'] = float(ds['attendance_pct'] or 0.0)
            ds['avg_marks'] = float(ds['avg_marks'] or 0.0)
            ds['allocated_budget'] = float(ds['allocated_budget'] or 0.0)

        cursor.execute("""
            SELECT ea.approval_id, ea.request_type, ea.title, ea.priority, ea.requested_amount, ea.created_at,
                   d.department_code
            FROM executive_approval ea
            LEFT JOIN department d ON ea.department_id = d.department_id
            WHERE ea.status = 'PENDING'
            ORDER BY FIELD(ea.priority, 'URGENT', 'HIGH', 'NORMAL'), ea.created_at DESC
            LIMIT 4
        """)
        pending_approvals_list = cursor.fetchall()

        cursor.execute("""
            SELECT a.log_id, a.action, a.table_name, a.record_id, a.description, a.created_at AS timestamp,
                   u.first_name, u.last_name, u.role
            FROM audit_log a
            JOIN users u ON a.user_id = u.user_id
            ORDER BY a.created_at DESC, a.log_id DESC
            LIMIT 6
        """)
        recent_logs = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/dashboard.html',
                               total_active_users=total_active_users,
                               total_students=total_students,
                               total_faculty=total_faculty,
                               total_admins=total_admins,
                               total_depts=total_depts,
                               total_drives=total_drives,
                               total_placed=total_placed,
                               campus_att_pct=campus_att_pct,
                               campus_avg_marks=campus_avg_marks,
                               total_pending_approvals=total_pending_approvals,
                               pending_exec_approvals=pending_exec_approvals,
                               pending_leave_escalations=pending_leave_escalations,
                               unresolved_security_alerts=unresolved_security_alerts,
                               fee_collected=fee_collected,
                               fee_due=fee_due,
                               fy_expense=fy_expense,
                               dept_stats=dept_stats,
                               pending_approvals_list=pending_approvals_list,
                               recent_logs=recent_logs)


    @app.route('/super-head/performance')
    @login_required(['SUPER_HEAD'])
    def super_head_performance():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN student_status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_cnt,
                   SUM(CASE WHEN student_status = 'GRADUATED' THEN 1 ELSE 0 END) AS grad_cnt,
                   SUM(CASE WHEN student_status IN ('SUSPENDED', 'DROPPED') THEN 1 ELSE 0 END) AS other_cnt
            FROM student
        """)
        student_strength = cursor.fetchone()

        cursor.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_cnt,
                   SUM(CASE WHEN employment_type = 'FULL_TIME' THEN 1 ELSE 0 END) AS full_time_cnt
            FROM faculty
        """)
        faculty_strength = cursor.fetchone()

        cursor.execute("""
            SELECT d.department_id, d.department_code, d.department_name,
                   COUNT(DISTINCT s.student_id) AS student_count,
                   COUNT(DISTINCT f.faculty_id) AS faculty_count,
                   COALESCE((
                       SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1)
                       FROM attendance a JOIN student st ON a.student_id = st.student_id WHERE st.department_id = d.department_id
                   ), 0.0) AS attendance_pct,
                   COALESCE((
                       SELECT ROUND(AVG(m.total_marks), 1)
                       FROM marks m JOIN student st ON m.student_id = st.student_id WHERE st.department_id = d.department_id
                   ), 0.0) AS avg_marks,
                   COALESCE((
                       SELECT COUNT(*)
                       FROM student_application sa JOIN student st ON sa.student_id = st.student_id
                       WHERE st.department_id = d.department_id AND sa.status = 'SELECTED'
                   ), 0) AS placed_count
            FROM department d
            LEFT JOIN student s ON d.department_id = s.department_id AND s.student_status = 'ACTIVE'
            LEFT JOIN faculty f ON d.department_id = f.department_id AND f.status = 'ACTIVE'
            GROUP BY d.department_id, d.department_code, d.department_name
            ORDER BY avg_marks DESC, attendance_pct DESC
        """)
        dept_comparison = cursor.fetchall()
        for dc in dept_comparison:
            dc['attendance_pct'] = float(dc['attendance_pct'] or 0.0)
            dc['avg_marks'] = float(dc['avg_marks'] or 0.0)

        cursor.execute("""
            SELECT sub.subject_code, sub.subject_name, d.department_code,
                   COUNT(m.marks_id) AS evaluated_count,
                   COALESCE(ROUND(AVG(m.total_marks), 1), 0.0) AS avg_score,
                   COALESCE((
                       SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1)
                       FROM class_session cs JOIN attendance a ON cs.session_id = a.session_id
                       WHERE cs.subject_id = sub.subject_id
                   ), 0.0) AS attendance_pct
            FROM subject sub
            JOIN department d ON sub.department_id = d.department_id
            LEFT JOIN marks m ON sub.subject_id = m.subject_id
            GROUP BY sub.subject_id, sub.subject_code, sub.subject_name, d.department_code
            HAVING evaluated_count > 0 OR attendance_pct > 0
            ORDER BY avg_score DESC
        """)
        subject_trends = cursor.fetchall()
        for st in subject_trends:
            st['avg_score'] = float(st['avg_score'] or 0.0)
            st['attendance_pct'] = float(st['attendance_pct'] or 0.0)

        cursor.execute("""
            SELECT COUNT(DISTINCT d.drive_id) AS total_drives,
                   COUNT(DISTINCT sa.application_id) AS total_applications,
                   SUM(CASE WHEN sa.status = 'SHORTLISTED' THEN 1 ELSE 0 END) AS shortlisted_cnt,
                   SUM(CASE WHEN sa.status = 'SELECTED' THEN 1 ELSE 0 END) AS selected_cnt,
                   ROUND(AVG(d.package_in_lpa), 2) AS avg_lpa,
                   MAX(d.package_in_lpa) AS max_lpa
            FROM drive d
            LEFT JOIN student_application sa ON d.drive_id = sa.drive_id
        """)
        placement_metrics = cursor.fetchone()

        cursor.execute("""
            SELECT d.drive_title, c.company_name, d.package_in_lpa, d.drive_date, d.drive_status,
                   COUNT(sa.application_id) AS applicants,
                   SUM(CASE WHEN sa.status = 'SELECTED' THEN 1 ELSE 0 END) AS selected_cnt
            FROM drive d
            JOIN company c ON d.company_id = c.company_id
            LEFT JOIN student_application sa ON d.drive_id = sa.drive_id
            GROUP BY d.drive_id, d.drive_title, c.company_name, d.package_in_lpa, d.drive_date, d.drive_status
            ORDER BY d.drive_date DESC
        """)
        drive_breakdown = cursor.fetchall()

        cursor.execute("""
            SELECT YEAR(admission_date) AS adm_year, COUNT(*) AS student_intake
            FROM student
            GROUP BY YEAR(admission_date)
            ORDER BY adm_year ASC
        """)
        yearly_growth = cursor.fetchall()
        cursor.execute("""
            SELECT YEAR(joining_date) AS join_year, COUNT(*) AS faculty_hires
            FROM faculty
            GROUP BY YEAR(joining_date)
            ORDER BY join_year ASC
        """)
        faculty_growth = {r['join_year']: r['faculty_hires'] for r in cursor.fetchall()}
        for yg in yearly_growth:
            yg['faculty_hires'] = faculty_growth.get(yg['adm_year'], 0)

        cursor.close()
        conn.close()

        return render_template('super_head/performance.html',
                               student_strength=student_strength,
                               faculty_strength=faculty_strength,
                               dept_comparison=dept_comparison,
                               subject_trends=subject_trends,
                               placement_metrics=placement_metrics,
                               drive_breakdown=drive_breakdown,
                               yearly_growth=yearly_growth)


    @app.route('/super-head/departments')
    @login_required(['SUPER_HEAD'])
    def super_head_departments():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT d.department_id, d.department_name, d.department_code, d.description,
                   CONCAT(hu.first_name, ' ', hu.last_name) AS hod_name,
                   hf.designation AS hod_designation,
                   (SELECT COUNT(*) FROM student s WHERE s.department_id = d.department_id AND s.student_status = 'ACTIVE') AS student_count,
                   (SELECT COUNT(*) FROM faculty f WHERE f.department_id = d.department_id AND f.status = 'ACTIVE') AS faculty_count,
                   (SELECT COUNT(*) FROM course c WHERE c.department_id = d.department_id) AS course_count,
                   (SELECT COUNT(*) FROM subject sub WHERE sub.department_id = d.department_id) AS subject_count,
                   COALESCE((
                       SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1)
                       FROM attendance a JOIN student st ON a.student_id = st.student_id WHERE st.department_id = d.department_id
                   ), 0.0) AS attendance_pct,
                   COALESCE((
                       SELECT ROUND(AVG(m.total_marks), 1)
                       FROM marks m JOIN student st ON m.student_id = st.student_id WHERE st.department_id = d.department_id
                   ), 0.0) AS avg_marks,
                   COALESCE((
                       SELECT db.allocated_amount FROM department_budget db
                       WHERE db.department_id = d.department_id AND db.financial_year = '2026-27' LIMIT 1
                   ), 0.0) AS allocated_budget,
                   COALESCE((
                       SELECT SUM(ie.amount) FROM institutional_expense ie
                       WHERE ie.department_id = d.department_id AND ie.financial_year = '2026-27'
                   ), 0.0) AS spent_amount
            FROM department d
            LEFT JOIN faculty hf ON d.hod_faculty_id = hf.faculty_id
            LEFT JOIN users hu ON hf.user_id = hu.user_id
            ORDER BY d.department_name
        """)
        departments = cursor.fetchall()
        for d in departments:
            d['attendance_pct'] = float(d['attendance_pct'] or 0.0)
            d['avg_marks'] = float(d['avg_marks'] or 0.0)
            d['allocated_budget'] = float(d['allocated_budget'] or 0.0)
            d['spent_amount'] = float(d['spent_amount'] or 0.0)

        cursor.close()
        conn.close()

        return render_template('super_head/departments.html', departments=departments)


    @app.route('/super-head/admins', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_admins():
        user_id = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            first_name = request.form.get('first_name')
            last_name = request.form.get('last_name')
            email = request.form.get('email')
            phone = request.form.get('phone')
            password = request.form.get('password', 'test123')
            designation = request.form.get('designation', 'Academic Administrator')
            dept_id = request.form.get('department_id') or None

            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("Email already registered in system.", "danger")
            else:
                pw_hash = hash_password(password)
                cursor.execute(
                    "INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status) VALUES (%s, %s, %s, %s, %s, 'ADMIN', 'ACTIVE')",
                    (first_name, last_name, email, phone, pw_hash)
                )
                new_uid = cursor.lastrowid

                cursor.execute(
                    """INSERT INTO admin (user_id, department_id, designation, date_of_birth, gender, qualification,
                                         joining_date, salary, address, status)
                       VALUES (%s, %s, %s, '1985-01-01', 'MALE', 'Master of Administration', CURRENT_DATE, 80000.0, 'Campus Admin Wing', 'ACTIVE')""",
                    (new_uid, dept_id, designation)
                )
                conn.commit()
                log_audit(user_id, 'INSERT', 'admin', cursor.lastrowid, f"Created administrator {first_name} {last_name}")
                flash(f"Administrator {first_name} {last_name} created successfully!", "success")
                return redirect(url_for('super_head_admins'))

        cursor.execute("""
            SELECT a.admin_id, u.user_id, u.first_name, u.last_name, u.email, u.phone,
                   a.designation, d.department_name, a.status, a.salary, u.last_login
            FROM admin a
            JOIN users u ON a.user_id = u.user_id
            LEFT JOIN department d ON a.department_id = d.department_id
            ORDER BY a.admin_id
        """)
        admins = cursor.fetchall()

        cursor.execute("SELECT department_id, department_name FROM department ORDER BY department_name")
        departments = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/admins.html', admins=admins, departments=departments)


    @app.route('/super-head/approvals', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_approvals():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            req_type = request.form.get('request_type', 'BUDGET_PROPOSAL')
            title = request.form.get('title', '').strip()
            description = request.form.get('description', '').strip()
            dept_id = request.form.get('department_id') or None
            amount = float(request.form.get('requested_amount') or 0)
            priority = request.form.get('priority', 'NORMAL')

            if not title or not description:
                flash("Proposal title and description are required.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO executive_approval (request_type, title, description, department_id, requested_by, requested_amount, priority, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING')
                """, (req_type, title, description, dept_id, sh_uid, amount, priority))
                conn.commit()
                log_audit(sh_uid, 'INSERT', 'executive_approval', cursor.lastrowid, f"Logged executive proposal: {title}")
                flash("Executive proposal logged for review!", "success")
                return redirect(url_for('super_head_approvals'))

        status_filter = request.args.get('status', '')

        app_query = """
            SELECT ea.*, d.department_code, d.department_name,
                   CONCAT(ru.first_name, ' ', ru.last_name) AS requester_name,
                   CONCAT(rv.first_name, ' ', rv.last_name) AS reviewer_name
            FROM executive_approval ea
            LEFT JOIN department d ON ea.department_id = d.department_id
            LEFT JOIN users ru ON ea.requested_by = ru.user_id
            LEFT JOIN users rv ON ea.reviewed_by = rv.user_id
            WHERE 1=1
        """
        params = []
        if status_filter:
            app_query += " AND ea.status = %s"
            params.append(status_filter)
        app_query += " ORDER BY FIELD(ea.status, 'PENDING', 'APPROVED', 'REJECTED'), FIELD(ea.priority, 'URGENT', 'HIGH', 'NORMAL'), ea.created_at DESC"
        cursor.execute(app_query, tuple(params))
        proposals = cursor.fetchall()

        cursor.execute("""
            SELECT lr.*, u.first_name, u.last_name, u.role,
                   COALESCE(fd.department_code, sd.department_code, 'GEN') AS department_code,
                   DATEDIFF(lr.to_date, lr.from_date) + 1 AS total_days
            FROM leave_request lr
            JOIN users u ON lr.user_id = u.user_id
            LEFT JOIN faculty f ON u.user_id = f.user_id
            LEFT JOIN department fd ON f.department_id = fd.department_id
            LEFT JOIN student s ON u.user_id = s.user_id
            LEFT JOIN department sd ON s.department_id = sd.department_id
            WHERE lr.curr_status IN ('INITIAL_STAGE', 'PROCESSING')
            ORDER BY FIELD(u.role, 'FACULTY', 'STUDENT'), lr.applied_at DESC
        """)
        escalated_leaves = cursor.fetchall()

        cursor.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS pending_cnt,
                   SUM(CASE WHEN status = 'APPROVED' THEN 1 ELSE 0 END) AS approved_cnt,
                   SUM(CASE WHEN status = 'REJECTED' THEN 1 ELSE 0 END) AS rejected_cnt
            FROM executive_approval
        """)
        summary = cursor.fetchone() or {'total': 0, 'pending_cnt': 0, 'approved_cnt': 0, 'rejected_cnt': 0}

        cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
        departments = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/approvals.html',
                               proposals=proposals,
                               escalated_leaves=escalated_leaves,
                               summary=summary,
                               departments=departments,
                               status_filter=status_filter)


    @app.route('/super-head/approvals/decide/<int:approval_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_approval_decide(approval_id):
        sh_uid = session['user']['user_id']
        decision = request.form.get('decision', 'APPROVED')
        notes = request.form.get('decision_notes', '').strip()
        if decision not in ('APPROVED', 'REJECTED'):
            decision = 'APPROVED'

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            UPDATE executive_approval
            SET status = %s, reviewed_by = %s, decision_notes = %s, reviewed_at = CURRENT_TIMESTAMP
            WHERE approval_id = %s
        """, (decision, sh_uid, notes or f"Executive decision: {decision}", approval_id))
        conn.commit()
        audit_act = 'APPROVE' if decision == 'APPROVED' else 'REJECT'
        log_audit(sh_uid, audit_act, 'executive_approval', approval_id, f"Executive proposal #{approval_id} {decision}")
        cursor.close()
        conn.close()
        flash(f"Proposal #{approval_id} marked {decision}.", "success" if decision == 'APPROVED' else "info")
        return redirect(url_for('super_head_approvals'))


    @app.route('/super-head/approvals/leave/<int:request_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_leave_decide(request_id):
        sh_uid = session['user']['user_id']
        decision = request.form.get('decision', 'APPROVED')
        comment = request.form.get('reviewer_comment', '').strip()
        if decision not in ('APPROVED', 'REJECTED'):
            decision = 'APPROVED'

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            UPDATE leave_request
            SET curr_status = %s, reviewed_by = %s, reviewer_comment = %s, reviewed_at = CURRENT_TIMESTAMP
            WHERE request_id = %s
        """, (decision, sh_uid, comment or f"Executive {decision} by Super Head", request_id))
        conn.commit()
        log_audit(sh_uid, 'APPROVE' if decision == 'APPROVED' else 'REJECT', 'leave_request', request_id, f"Super Head {decision} leave #{request_id}")
        cursor.close()
        conn.close()
        flash(f"Escalated leave request #{request_id} {decision.lower()}.", "success")
        return redirect(url_for('super_head_approvals'))


    @app.route('/super-head/strategic-planning', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_strategic_planning():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            category = request.form.get('category', 'ACADEMIC_EXCELLENCE')
            dept_id = request.form.get('department_id') or None
            target_metric = request.form.get('target_metric', '').strip()
            progress_pct = int(request.form.get('progress_pct') or 0)
            target_date = request.form.get('target_date')
            owner_name = request.form.get('owner_name', 'Dr. Rajesh Verma').strip()
            status = request.form.get('status', 'ON_TRACK')

            if not title or not target_metric or not target_date:
                flash("Title, target metric, and target date are required.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO strategic_goal (department_id, title, category, target_metric, progress_pct, target_date, owner_name, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (dept_id, title, category, target_metric, progress_pct, target_date, owner_name, status))
                conn.commit()
                log_audit(sh_uid, 'INSERT', 'strategic_goal', cursor.lastrowid, f"Added strategic goal: {title}")
                flash("Strategic goal added to institutional roadmap!", "success")
                return redirect(url_for('super_head_strategic_planning'))

        status_filter = request.args.get('status', '')
        query = """
            SELECT sg.*, d.department_code, d.department_name
            FROM strategic_goal sg
            LEFT JOIN department d ON sg.department_id = d.department_id
            WHERE 1=1
        """
        params = []
        if status_filter:
            query += " AND sg.status = %s"
            params.append(status_filter)
        query += " ORDER BY FIELD(sg.status, 'AT_RISK', 'ON_TRACK', 'PLANNED', 'COMPLETED'), sg.target_date ASC"
        cursor.execute(query, tuple(params))
        goals = cursor.fetchall()

        cursor.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_cnt,
                   SUM(CASE WHEN status = 'AT_RISK' THEN 1 ELSE 0 END) AS risk_cnt,
                   ROUND(AVG(progress_pct), 1) AS avg_progress
            FROM strategic_goal
        """)
        summary = cursor.fetchone() or {'total': 0, 'completed_cnt': 0, 'risk_cnt': 0, 'avg_progress': 0}

        cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
        departments = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/strategic_planning.html',
                               goals=goals,
                               summary=summary,
                               departments=departments,
                               status_filter=status_filter)


    @app.route('/super-head/strategic-planning/update/<int:goal_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_goal_update(goal_id):
        sh_uid = session['user']['user_id']
        progress_pct = int(request.form.get('progress_pct') or 0)
        status = request.form.get('status', 'ON_TRACK')
        if progress_pct >= 100:
            status = 'COMPLETED'
            progress_pct = 100

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("UPDATE strategic_goal SET progress_pct = %s, status = %s WHERE goal_id = %s", (progress_pct, status, goal_id))
        conn.commit()
        log_audit(sh_uid, 'UPDATE', 'strategic_goal', goal_id, f"Updated strategic goal #{goal_id} to {progress_pct}% ({status})")
        cursor.close()
        conn.close()
        flash("Strategic milestone progress updated!", "success")
        return redirect(url_for('super_head_strategic_planning'))


    @app.route('/super-head/policies', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_policies():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            policy_code = request.form.get('policy_code', '').strip().upper()
            title = request.form.get('title', '').strip()
            category = request.form.get('category', 'GOVERNANCE')
            version = request.form.get('version', 'v1.0').strip()
            effective_date = request.form.get('effective_date') or datetime.date.today().strftime('%Y-%m-%d')
            review_due_date = request.form.get('review_due_date') or '2027-06-30'
            summary_txt = request.form.get('summary', '').strip()
            status = request.form.get('status', 'ACTIVE')

            if not policy_code or not title or not summary_txt:
                flash("Policy code, title, and summary are required.", "danger")
            else:
                cursor.execute("SELECT policy_id FROM institutional_policy WHERE policy_code = %s", (policy_code,))
                if cursor.fetchone():
                    flash("Policy code already exists.", "danger")
                else:
                    cursor.execute("""
                        INSERT INTO institutional_policy (policy_code, title, category, version, effective_date, review_due_date, summary, status, published_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (policy_code, title, category, version, effective_date, review_due_date, summary_txt, status, sh_uid))
                    conn.commit()
                    log_audit(sh_uid, 'INSERT', 'institutional_policy', cursor.lastrowid, f"Published policy {policy_code}: {title}")
                    flash(f"Policy {policy_code} published successfully!", "success")
                    return redirect(url_for('super_head_policies'))

        cursor.execute("""
            SELECT p.*, CONCAT(u.first_name, ' ', u.last_name) AS publisher_name
            FROM institutional_policy p
            LEFT JOIN users u ON p.published_by = u.user_id
            ORDER BY p.effective_date DESC
        """)
        policies = cursor.fetchall()

        summary = {
            'total': len(policies),
            'active': sum(1 for p in policies if p['status'] == 'ACTIVE'),
            'under_review': sum(1 for p in policies if p['status'] == 'UNDER_REVIEW'),
            'acknowledgements': sum(p['acknowledgement_count'] or 0 for p in policies),
        }

        cursor.close()
        conn.close()

        return render_template('super_head/policies.html', policies=policies, summary=summary)


    @app.route('/super-head/policies/status/<int:policy_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_policy_status(policy_id):
        sh_uid = session['user']['user_id']
        status = request.form.get('status', 'ACTIVE')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("UPDATE institutional_policy SET status = %s WHERE policy_id = %s", (status, policy_id))
        conn.commit()
        log_audit(sh_uid, 'UPDATE', 'institutional_policy', policy_id, f"Updated policy #{policy_id} status to {status}")
        cursor.close()
        conn.close()
        flash("Policy governance status updated.", "info")
        return redirect(url_for('super_head_policies'))


    @app.route('/super-head/accreditation', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_accreditation():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            body_name = request.form.get('body_name', 'NAAC')
            criterion_title = request.form.get('criterion_title', '').strip()
            dept_id = request.form.get('department_id') or None
            target_grade = request.form.get('target_grade', 'A+').strip()
            current_score = request.form.get('current_score', 'Pending').strip()
            readiness_pct = int(request.form.get('readiness_pct') or 70)
            deadline_date = request.form.get('deadline_date')
            compliance_status = request.form.get('compliance_status', 'IN_PROGRESS')
            owner_name = request.form.get('owner_name', 'IQAC Cell').strip()
            notes = request.form.get('notes', '').strip()

            if not criterion_title or not deadline_date:
                flash("Criterion title and deadline date are required.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO accreditation_record (body_name, criterion_title, department_id, target_grade, current_score, readiness_pct, deadline_date, compliance_status, owner_name, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (body_name, criterion_title, dept_id, target_grade, current_score, readiness_pct, deadline_date, compliance_status, owner_name, notes))
                conn.commit()
                log_audit(sh_uid, 'INSERT', 'accreditation_record', cursor.lastrowid, f"Added {body_name} criterion: {criterion_title}")
                flash("Accreditation & compliance criterion added!", "success")
                return redirect(url_for('super_head_accreditation'))

        body_filter = request.args.get('body_name', '')
        query = """
            SELECT ar.*, d.department_code, d.department_name
            FROM accreditation_record ar
            LEFT JOIN department d ON ar.department_id = d.department_id
            WHERE 1=1
        """
        params = []
        if body_filter:
            query += " AND ar.body_name = %s"
            params.append(body_filter)
        query += " ORDER BY FIELD(ar.compliance_status, 'ACTION_REQUIRED', 'IN_PROGRESS', 'COMPLIANT'), ar.deadline_date ASC"
        cursor.execute(query, tuple(params))
        records = cursor.fetchall()

        cursor.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN compliance_status = 'COMPLIANT' THEN 1 ELSE 0 END) AS compliant_cnt,
                   SUM(CASE WHEN compliance_status = 'ACTION_REQUIRED' THEN 1 ELSE 0 END) AS action_cnt,
                   ROUND(AVG(readiness_pct), 1) AS avg_readiness
            FROM accreditation_record
        """)
        summary = cursor.fetchone() or {'total': 0, 'compliant_cnt': 0, 'action_cnt': 0, 'avg_readiness': 0}

        cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
        departments = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/accreditation.html',
                               records=records,
                               summary=summary,
                               departments=departments,
                               body_filter=body_filter)


    @app.route('/super-head/accreditation/update/<int:record_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_accreditation_update(record_id):
        sh_uid = session['user']['user_id']
        readiness_pct = int(request.form.get('readiness_pct') or 80)
        compliance_status = request.form.get('compliance_status', 'IN_PROGRESS')
        current_score = request.form.get('current_score', '').strip()
        notes = request.form.get('notes', '').strip()

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            UPDATE accreditation_record
            SET readiness_pct = %s, compliance_status = %s, current_score = %s, notes = %s
            WHERE record_id = %s
        """, (readiness_pct, compliance_status, current_score, notes, record_id))
        conn.commit()
        log_audit(sh_uid, 'UPDATE', 'accreditation_record', record_id, f"Updated accreditation #{record_id} ({compliance_status}, {readiness_pct}%)")
        cursor.close()
        conn.close()
        flash("Compliance record updated!", "success")
        return redirect(url_for('super_head_accreditation'))


    @app.route('/super-head/meetings', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_meetings():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            meeting_type = request.form.get('meeting_type', 'BOARD_OF_GOVERNORS')
            meeting_date = request.form.get('meeting_date')
            start_time = request.form.get('start_time', '10:30 AM').strip()
            venue = request.form.get('venue', 'Executive Boardroom').strip()
            agenda = request.form.get('agenda', '').strip()
            action_items = request.form.get('action_items', '').strip()

            if not title or not meeting_date or not agenda:
                flash("Meeting title, date, and agenda are required.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO board_meeting (title, meeting_type, meeting_date, start_time, venue, agenda, action_items, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'SCHEDULED')
                """, (title, meeting_type, meeting_date, start_time, venue, agenda, action_items))
                conn.commit()
                log_audit(sh_uid, 'INSERT', 'board_meeting', cursor.lastrowid, f"Scheduled executive meeting: {title}")
                flash("Executive board meeting scheduled!", "success")
                return redirect(url_for('super_head_meetings'))

        cursor.execute("SELECT * FROM board_meeting ORDER BY FIELD(status, 'SCHEDULED', 'COMPLETED', 'CANCELLED'), meeting_date DESC")
        meetings = cursor.fetchall()

        summary = {
            'total': len(meetings),
            'scheduled': sum(1 for m in meetings if m['status'] == 'SCHEDULED'),
            'completed': sum(1 for m in meetings if m['status'] == 'COMPLETED'),
            'with_actions': sum(1 for m in meetings if m['action_items']),
        }

        cursor.close()
        conn.close()

        return render_template('super_head/meetings.html', meetings=meetings, summary=summary)


    @app.route('/super-head/meetings/update/<int:meeting_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_meeting_update(meeting_id):
        sh_uid = session['user']['user_id']
        status = request.form.get('status', 'COMPLETED')
        minutes_summary = request.form.get('minutes_summary', '').strip()
        action_items = request.form.get('action_items', '').strip()

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            UPDATE board_meeting
            SET status = %s, minutes_summary = %s, action_items = %s
            WHERE meeting_id = %s
        """, (status, minutes_summary, action_items, meeting_id))
        conn.commit()
        log_audit(sh_uid, 'UPDATE', 'board_meeting', meeting_id, f"Recorded minutes/status ({status}) for meeting #{meeting_id}")
        cursor.close()
        conn.close()
        flash("Meeting minutes & action items saved!", "success")
        return redirect(url_for('super_head_meetings'))


    @app.route('/super-head/finance')
    @login_required(['SUPER_HEAD'])
    def super_head_finance():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT COALESCE(SUM(total_amount), 0) AS total_billed,
                   COALESCE(SUM(paid_amount), 0) AS total_collected,
                   COALESCE(SUM(due_amount), 0) AS total_outstanding,
                   SUM(CASE WHEN status = 'PAID' THEN 1 ELSE 0 END) AS paid_count,
                   SUM(CASE WHEN status IN ('PARTIAL', 'DUE', 'OVERDUE') THEN 1 ELSE 0 END) AS pending_count
            FROM student_fee
        """)
        fee_summary = cursor.fetchone()
        for k in ('total_billed', 'total_collected', 'total_outstanding'):
            fee_summary[k] = float(fee_summary[k] or 0.0)
        fee_summary['collection_pct'] = round((fee_summary['total_collected'] / fee_summary['total_billed'] * 100), 1) if fee_summary['total_billed'] > 0 else 0.0

        cursor.execute("""
            SELECT academic_year,
                   COUNT(*) AS fee_records,
                   COALESCE(SUM(total_amount), 0) AS billed,
                   COALESCE(SUM(paid_amount), 0) AS collected,
                   COALESCE(SUM(due_amount), 0) AS due
            FROM student_fee
            GROUP BY academic_year
            ORDER BY academic_year DESC
        """)
        fee_by_year = cursor.fetchall()
        for r in fee_by_year:
            r['billed'] = float(r['billed'] or 0)
            r['collected'] = float(r['collected'] or 0)
            r['due'] = float(r['due'] or 0)

        cursor.execute("SELECT COALESCE(SUM(salary), 0) AS faculty_payroll FROM faculty WHERE status = 'ACTIVE'")
        faculty_payroll = float(cursor.fetchone()['faculty_payroll'] or 0.0)
        cursor.execute("SELECT COALESCE(SUM(salary), 0) AS admin_payroll FROM admin WHERE status = 'ACTIVE'")
        admin_payroll = float(cursor.fetchone()['admin_payroll'] or 0.0)
        cursor.execute("SELECT COALESCE(SUM(salary), 0) AS exec_payroll FROM super_head WHERE status = 'ACTIVE'")
        exec_payroll = float(cursor.fetchone()['exec_payroll'] or 0.0)
        monthly_payroll = faculty_payroll + admin_payroll + exec_payroll

        cursor.execute("""
            SELECT financial_year, COALESCE(SUM(amount), 0) AS total_expenses, COUNT(*) AS expense_items
            FROM institutional_expense
            GROUP BY financial_year
            ORDER BY financial_year DESC
        """)
        fy_expenses = cursor.fetchall()
        for fe in fy_expenses:
            fe['total_expenses'] = float(fe['total_expenses'] or 0)

        cursor.execute("""
            SELECT d.department_code, d.department_name,
                   COALESCE((SELECT db.allocated_amount FROM department_budget db WHERE db.department_id = d.department_id AND db.financial_year = '2026-27' LIMIT 1), 0) AS allocated,
                   COALESCE((SELECT SUM(ie.amount) FROM institutional_expense ie WHERE ie.department_id = d.department_id AND ie.financial_year = '2026-27'), 0) AS spent,
                   COALESCE((SELECT SUM(sf.paid_amount) FROM student_fee sf JOIN student st ON sf.student_id = st.student_id WHERE st.department_id = d.department_id), 0) AS fee_revenue,
                   COALESCE((SELECT SUM(sf.due_amount) FROM student_fee sf JOIN student st ON sf.student_id = st.student_id WHERE st.department_id = d.department_id), 0) AS fee_due
            FROM department d
            ORDER BY d.department_name
        """)
        dept_finance = cursor.fetchall()
        for df in dept_finance:
            df['allocated'] = float(df['allocated'] or 0)
            df['spent'] = float(df['spent'] or 0)
            df['fee_revenue'] = float(df['fee_revenue'] or 0)
            df['fee_due'] = float(df['fee_due'] or 0)

        cursor.execute("""
            SELECT sf.fee_id, sf.semester, sf.academic_year, sf.total_amount, sf.paid_amount, sf.due_amount, sf.status,
                   u.first_name, u.last_name, s.enrollment_number, d.department_code
            FROM student_fee sf
            JOIN student s ON sf.student_id = s.student_id
            JOIN users u ON s.user_id = u.user_id
            JOIN department d ON s.department_id = d.department_id
            WHERE sf.due_amount > 0
            ORDER BY sf.due_amount DESC
        """)
        outstanding_accounts = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/finance.html',
                               fee_summary=fee_summary,
                               fee_by_year=fee_by_year,
                               monthly_payroll=monthly_payroll,
                               faculty_payroll=faculty_payroll,
                               admin_payroll=admin_payroll,
                               exec_payroll=exec_payroll,
                               fy_expenses=fy_expenses,
                               dept_finance=dept_finance,
                               outstanding_accounts=outstanding_accounts)


    @app.route('/super-head/budget', methods=['GET', 'POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_budget():
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            dept_id = request.form.get('department_id')
            fy = request.form.get('financial_year', '2026-27').strip()
            allocated_amount = float(request.form.get('allocated_amount') or 0)
            status = request.form.get('status', 'APPROVED')
            notes = request.form.get('notes', '').strip()

            if not dept_id or allocated_amount <= 0:
                flash("Valid department and budget allocation amount are required.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO department_budget (department_id, financial_year, allocated_amount, status, notes, approved_by)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE allocated_amount = VALUES(allocated_amount), status = VALUES(status), notes = VALUES(notes), approved_by = VALUES(approved_by)
                """, (dept_id, fy, allocated_amount, status, notes, sh_uid))
                conn.commit()
                log_audit(sh_uid, 'UPDATE', 'department_budget', dept_id, f"Set FY {fy} budget for dept #{dept_id} to ₹{allocated_amount:,.0f}")
                flash("Department budget allocation saved!", "success")
                return redirect(url_for('super_head_budget'))

        fy_filter = request.args.get('fy', '2026-27')

        cursor.execute("""
            SELECT db.*, d.department_code, d.department_name,
                   COALESCE((SELECT SUM(ie.amount) FROM institutional_expense ie WHERE ie.department_id = db.department_id AND ie.financial_year = db.financial_year), 0) AS spent_amount
            FROM department_budget db
            JOIN department d ON db.department_id = d.department_id
            WHERE db.financial_year = %s
            ORDER BY db.allocated_amount DESC
        """, (fy_filter,))
        budgets = cursor.fetchall()
        total_allocated = 0.0
        total_dept_spent = 0.0
        for b in budgets:
            b['allocated_amount'] = float(b['allocated_amount'] or 0)
            b['spent_amount'] = float(b['spent_amount'] or 0)
            b['remaining'] = b['allocated_amount'] - b['spent_amount']
            b['util_pct'] = round((b['spent_amount'] / b['allocated_amount'] * 100), 1) if b['allocated_amount'] > 0 else 0.0
            total_allocated += b['allocated_amount']
            total_dept_spent += b['spent_amount']

        cursor.execute("""
            SELECT ie.*, COALESCE(d.department_code, 'CENTRAL') AS department_code
            FROM institutional_expense ie
            LEFT JOIN department d ON ie.department_id = d.department_id
            WHERE ie.financial_year = %s
            ORDER BY ie.expense_date DESC
        """, (fy_filter,))
        expenses = cursor.fetchall()
        total_fy_expenses = sum(float(e['amount'] or 0) for e in expenses)

        cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
        departments = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('super_head/budget.html',
                               budgets=budgets,
                               expenses=expenses,
                               departments=departments,
                               fy_filter=fy_filter,
                               total_allocated=total_allocated,
                               total_dept_spent=total_dept_spent,
                               total_fy_expenses=total_fy_expenses)


    @app.route('/super-head/budget/expense', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_add_expense():
        sh_uid = session['user']['user_id']
        dept_id = request.form.get('department_id') or None
        category = request.form.get('category', 'INFRASTRUCTURE')
        title = request.form.get('title', '').strip()
        amount = float(request.form.get('amount') or 0)
        expense_date = request.form.get('expense_date') or datetime.date.today().strftime('%Y-%m-%d')
        fy = request.form.get('financial_year', '2026-27').strip()
        status = request.form.get('status', 'APPROVED')

        if not title or amount <= 0:
            flash("Expense title and positive amount are required.", "danger")
        else:
            conn = get_db()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                INSERT INTO institutional_expense (department_id, category, title, amount, expense_date, financial_year, status, approved_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (dept_id, category, title, amount, expense_date, fy, status, sh_uid))
            conn.commit()
            log_audit(sh_uid, 'INSERT', 'institutional_expense', cursor.lastrowid, f"Recorded expense: {title} (₹{amount:,.0f})")
            cursor.close()
            conn.close()
            flash("Institutional expense recorded!", "success")
        return redirect(url_for('super_head_budget', fy=fy))


    @app.route('/super-head/audit-logs')
    @login_required(['SUPER_HEAD'])
    def super_head_audit_logs():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        action_filter = request.args.get('action', '')
        role_filter = request.args.get('role', '')
        table_filter = request.args.get('table_name', '')

        query = """
            SELECT a.log_id, a.action, a.table_name, a.record_id, a.description, a.ip_address, a.created_at AS timestamp,
                   u.first_name, u.last_name, u.role, u.email
            FROM audit_log a
            JOIN users u ON a.user_id = u.user_id
            WHERE 1=1
        """
        params = []
        if action_filter:
            query += " AND a.action = %s"
            params.append(action_filter)
        if role_filter:
            query += " AND u.role = %s"
            params.append(role_filter)
        if table_filter:
            query += " AND a.table_name = %s"
            params.append(table_filter)
        query += " ORDER BY a.created_at DESC, a.log_id DESC LIMIT 150"
        cursor.execute(query, tuple(params))
        logs = cursor.fetchall()

        cursor.execute("SELECT DISTINCT table_name FROM audit_log WHERE table_name IS NOT NULL ORDER BY table_name")
        table_names = [r['table_name'] for r in cursor.fetchall()]

        cursor.close()
        conn.close()
        return render_template('super_head/audit_logs.html',
                               logs=logs,
                               table_names=table_names,
                               action_filter=action_filter,
                               role_filter=role_filter,
                               table_filter=table_filter)


    @app.route('/super-head/security')
    @login_required(['SUPER_HEAD'])
    def super_head_security():
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT se.*, u.first_name, u.last_name, u.role
            FROM security_event se
            LEFT JOIN users u ON se.user_id = u.user_id
            ORDER BY se.resolved ASC, FIELD(se.severity, 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'), se.created_at DESC
        """)
        security_events = cursor.fetchall()

        cursor.execute("""
            SELECT a.admin_id, u.user_id, u.first_name, u.last_name, u.email, a.designation, a.status, u.last_login
            FROM admin a
            JOIN users u ON a.user_id = u.user_id
            WHERE a.status != 'ACTIVE' OR u.status != 'ACTIVE' OR u.last_login IS NULL
        """)
        admin_risks = cursor.fetchall()

        cursor.execute("""
            SELECT u.user_id, u.first_name, u.last_name, u.email, u.role, u.status, u.last_login
            FROM users u
            WHERE u.status != 'ACTIVE'
            ORDER BY u.created_at DESC
        """)
        inactive_accounts = cursor.fetchall()

        cursor.execute("""
            SELECT a.log_id, a.action, a.table_name, a.record_id, a.description, a.ip_address, a.created_at,
                   u.first_name, u.last_name, u.role
            FROM audit_log a
            JOIN users u ON a.user_id = u.user_id
            WHERE a.action IN ('DELETE', 'REJECT', 'LOGIN_FAILED') OR a.table_name IN ('system_setting', 'admin', 'users')
            ORDER BY a.created_at DESC
            LIMIT 25
        """)
        critical_events = cursor.fetchall()

        cursor.execute("SELECT role, COUNT(*) AS total_cnt, SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_cnt FROM users GROUP BY role")
        role_access_review = cursor.fetchall()

        summary = {
            'open_incidents': sum(1 for s in security_events if not s['resolved']),
            'failed_logins': sum(1 for s in security_events if s['event_type'] in ('FAILED_LOGIN', 'SUSPICIOUS_LOGIN')),
            'inactive_users': len(inactive_accounts),
            'critical_logs': len(critical_events),
        }

        cursor.close()
        conn.close()

        return render_template('super_head/security.html',
                               security_events=security_events,
                               admin_risks=admin_risks,
                               inactive_accounts=inactive_accounts,
                               critical_events=critical_events,
                               role_access_review=role_access_review,
                               summary=summary)


    @app.route('/super-head/security/resolve/<int:event_id>', methods=['POST'])
    @login_required(['SUPER_HEAD'])
    def super_head_security_resolve(event_id):
        sh_uid = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("UPDATE security_event SET resolved = NOT resolved WHERE event_id = %s", (event_id,))
        conn.commit()
        log_audit(sh_uid, 'UPDATE', 'security_event', event_id, f"Toggled resolution status on security event #{event_id}")
        cursor.close()
        conn.close()
        flash(f"Security event #{event_id} status updated.", "success")
        return redirect(url_for('super_head_security'))


    @app.route('/super-head/diagnostics')
    @login_required(['SUPER_HEAD'])
    def super_head_diagnostics():
        import time
        t0 = time.perf_counter()
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SHOW TABLES")
        table_names = sorted(list(r.values())[0] for r in cursor.fetchall())
        table_stats = []
        total_rows = 0

        for t in table_names:
            try:
                cursor.execute(f"SELECT COUNT(*) AS row_count FROM `{t}`")
                count = int(cursor.fetchone()['row_count'])
                total_rows += count
                table_stats.append({'table': t, 'rows': count, 'status': 'HEALTHY'})
            except Exception as e:
                table_stats.append({'table': t, 'rows': 0, 'status': f'ERROR: {e}'})

        cursor.execute("""
            SELECT COUNT(*) AS fk_count
            FROM information_schema.TABLE_CONSTRAINTS
            WHERE CONSTRAINT_SCHEMA = DATABASE() AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        fk_count = cursor.fetchone()['fk_count']
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)

        cursor.close()
        conn.close()

        return render_template('super_head/diagnostics.html',
                               table_stats=table_stats,
                               total_tables=len(table_stats),
                               total_rows=total_rows,
                               fk_count=fk_count,
                               db_latency_ms=db_latency_ms)
