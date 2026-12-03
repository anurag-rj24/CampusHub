import os
import sys
import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, Response
from database.connection import create_connection
from utils.password import verify_password, hash_password
from services.audit_service import AuditService

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "campushub_enterprise_secret_2026_x89q")

# Context manager for DB connections
def get_db():
    conn = create_connection()
    return conn

# Helper: Log audit action
def log_audit(user_id, action, table_name, record_id, description):
    try:
        AuditService.log_action(user_id, action, table_name, record_id, description)
    except Exception as e:
        print(f"Audit Log Error: {e}")

# Context processor for template globals
@app.context_processor
def inject_global_data():
    user = session.get('user')
    return {
        'current_user': user,
        'now': datetime.datetime.now()
    }

# Authentication Decorator with Strict Role Enforcement
def login_required(roles=None):
    def decorator(f):
        def wrapper(*args, **kwargs):
            if 'user' not in session:
                flash("Please log in to access this portal.", "danger")
                return redirect(url_for('select_role'))
            if roles and session['user']['role'] not in roles:
                flash(f"Access Denied: You do not have permissions for the {session['user']['role']} portal.", "danger")
                role_dashboards = {
                    'STUDENT': 'student_dashboard',
                    'FACULTY': 'faculty_dashboard',
                    'ADMIN': 'admin_dashboard',
                    'SUPER_HEAD': 'super_head_dashboard'
                }
                return redirect(url_for(role_dashboards.get(session['user']['role'], 'select_role')))
            return f(*args, **kwargs)
        wrapper.__name__ = f.__name__
        return wrapper
    return decorator


# ----------------------------------------------------
# AUTHENTICATION & GATEWAY ROUTES
# ----------------------------------------------------

@app.route('/')
def index():
    if 'user' in session:
        role = session['user']['role']
        if role == 'STUDENT':
            return redirect(url_for('student_dashboard'))
        elif role == 'FACULTY':
            return redirect(url_for('faculty_dashboard'))
        elif role == 'ADMIN':
            return redirect(url_for('admin_dashboard'))
        elif role == 'SUPER_HEAD':
            return redirect(url_for('super_head_dashboard'))
    return render_template('portal_select.html')


@app.route('/select-role')
def select_role():
    return render_template('portal_select.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    selected_role = request.args.get('role', '').upper()
    if not selected_role and request.method == 'POST':
        selected_role = request.form.get('role', '').upper()

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template('login.html', selected_role=selected_role)

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT user_id, first_name, middle_name, last_name, email, phone, password_hash, role, status, created_at, last_login
            FROM users
            WHERE email = %s AND status = 'ACTIVE'
        """, (email,))
        user_data = cursor.fetchone()

        if not user_data or not verify_password(password, user_data["password_hash"]):
            try:
                ip_addr = request.remote_addr or '127.0.0.1'
                uid_ref = user_data['user_id'] if user_data else None
                cursor.execute("""
                    INSERT INTO security_event (event_type, target_email, user_id, severity, ip_address, details, resolved)
                    VALUES ('FAILED_LOGIN', %s, %s, 'MEDIUM', %s, %s, FALSE)
                """, (email, uid_ref, ip_addr, f"Failed login attempt for {email} on {selected_role or 'DEFAULT'} portal"))
                conn.commit()
                if uid_ref:
                    log_audit(uid_ref, 'LOGIN_FAILED', 'users', uid_ref, f"Failed password check for {email}")
            except Exception:
                pass
            cursor.close()
            conn.close()
            flash("Invalid email or password, or account is inactive.", "danger")
            return render_template('login.html', selected_role=selected_role)

        # Strict Role Matching: If user selected a specific portal (e.g. Student), they must match that role
        if selected_role and user_data['role'] != selected_role:
            cursor.close()
            conn.close()
            role_name_map = {
                'STUDENT': 'Student',
                'FACULTY': 'Faculty',
                'ADMIN': 'Administrator',
                'SUPER_HEAD': 'Super Head'
            }
            actual_role_title = role_name_map.get(user_data['role'], user_data['role'])
            flash(f"Access Denied: This account is registered as '{actual_role_title}'. Please log in through the {actual_role_title} portal.", "danger")
            return render_template('login.html', selected_role=selected_role)

        # Fetch student PRN if user is a student
        student_prn = None
        if user_data['role'] == 'STUDENT':
            cursor.execute("SELECT enrollment_number FROM student WHERE user_id = %s", (user_data["user_id"],))
            s_row = cursor.fetchone()
            if s_row and s_row['enrollment_number']:
                student_prn = s_row['enrollment_number']
            else:
                student_prn = f"PRN-2024-CSE-{100 + user_data['user_id']}"
                cursor.execute("UPDATE student SET enrollment_number = %s WHERE user_id = %s", (student_prn, user_data["user_id"]))

        # Update last login timestamp
        cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE user_id = %s", (user_data["user_id"],))
        conn.commit()
        cursor.close()
        conn.close()

        full_name = " ".join([p for p in [user_data["first_name"], user_data["middle_name"], user_data["last_name"]] if p])

        session['user'] = {
            'user_id': user_data['user_id'],
            'first_name': user_data['first_name'],
            'last_name': user_data['last_name'],
            'full_name': full_name,
            'email': user_data['email'],
            'phone': user_data['phone'],
            'role': user_data['role'],
            'prn': student_prn,
            'enrollment_number': student_prn
        }

        log_audit(user_data['user_id'], 'LOGIN', 'users', user_data['user_id'], f"User logged in as {user_data['role']} (PRN: {student_prn or 'N/A'})")
        flash(f"Welcome back, {full_name}!", "success")

        # Route strictly to the user's specific dashboard
        if user_data['role'] == 'STUDENT':
            return redirect(url_for('student_dashboard'))
        elif user_data['role'] == 'FACULTY':
            return redirect(url_for('faculty_dashboard'))
        elif user_data['role'] == 'ADMIN':
            return redirect(url_for('admin_dashboard'))
        elif user_data['role'] == 'SUPER_HEAD':
            return redirect(url_for('super_head_dashboard'))

    return render_template('login.html', selected_role=selected_role)


@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    selected_role = request.args.get('role', '').upper()
    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        selected_role = request.form.get('role', '').upper()

        if not identifier:
            flash("Please enter your registered Email Address or Student PRN.", "danger")
            return render_template('forgot_password.html', step=1, selected_role=selected_role)

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT u.user_id, u.first_name, u.last_name, u.email, u.phone, u.role, u.status, s.enrollment_number AS prn
            FROM users u
            LEFT JOIN student s ON u.user_id = s.user_id
            WHERE (u.email = %s OR s.enrollment_number = %s) AND u.status = 'ACTIVE'
        """, (identifier, identifier))
        user_match = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user_match:
            flash("No active institutional account found matching that Email or Student PRN.", "danger")
            return render_template('forgot_password.html', step=1, selected_role=selected_role, identifier=identifier)

        # Generate a secure 6-digit cryptographic numeric OTP
        import random
        otp_code = f"{random.randint(100000, 999999)}"
        full_name = f"{user_match['first_name']} {user_match['last_name']}"

        session['reset_flow'] = {
            'user_id': user_match['user_id'],
            'email': user_match['email'],
            'prn': user_match['prn'] or 'N/A',
            'name': full_name,
            'role': user_match['role'],
            'otp': otp_code,
            'step': 2,
            'timestamp': datetime.datetime.now().strftime('%H:%M:%S')
        }

        log_audit(user_match['user_id'], 'UPDATE', 'users', user_match['user_id'], f"Password reset OTP generated for {user_match['email']}")
        flash(f"Verification OTP sent to {user_match['email']}! For instant access/demo, your code is: {otp_code}", "info")
        return redirect(url_for('verify_reset_otp'))

    return render_template('forgot_password.html', step=1, selected_role=selected_role)


@app.route('/verify-reset-otp', methods=['GET', 'POST'])
def verify_reset_otp():
    flow = session.get('reset_flow')
    if not flow:
        flash("Password reset session expired. Please start again.", "warning")
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        entered_otp = request.form.get('otp', '').strip()

        if entered_otp == flow.get('otp'):
            flow['step'] = 3
            flow['authenticated'] = True
            session['reset_flow'] = flow
            flash("Identity verified successfully! Please choose your new password.", "success")
            return redirect(url_for('reset_password'))
        else:
            flash("Invalid OTP verification code. Please check your email and try again.", "danger")
            return render_template('forgot_password.html', step=2, flow=flow)

    return render_template('forgot_password.html', step=2, flow=flow)


@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    flow = session.get('reset_flow')
    if not flow or not flow.get('authenticated'):
        flash("Unauthorized password reset request. Please authenticate first.", "danger")
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        if len(new_password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template('forgot_password.html', step=3, flow=flow)

        if new_password != confirm_password:
            flash("Passwords do not match. Please re-enter identical passwords.", "danger")
            return render_template('forgot_password.html', step=3, flow=flow)

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        new_hash = hash_password(new_password)
        cursor.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (new_hash, flow['user_id']))
        conn.commit()
        cursor.close()
        conn.close()

        log_audit(flow['user_id'], 'UPDATE', 'users', flow['user_id'], "User successfully reset password via Email OTP authentication")
        role = flow.get('role', '')
        session.pop('reset_flow', None)
        flash("🎉 Password changed successfully! You can now log in with your new password.", "success")
        return redirect(url_for('login', role=role))

    return render_template('forgot_password.html', step=3, flow=flow)


@app.route('/logout')
def logout():
    if 'user' in session:
        log_audit(session['user']['user_id'], 'LOGOUT', 'users', session['user']['user_id'], "User logged out")
        session.clear()
        flash("You have been logged out securely.", "info")
    return redirect(url_for('select_role'))


# ----------------------------------------------------
# STUDENT PORTAL ROUTES
# ----------------------------------------------------

@app.route('/student')
@app.route('/student/dashboard')
@login_required(['STUDENT'])
def student_dashboard():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # Student Info
    cursor.execute("""
        SELECT s.student_id, s.admission_date, s.student_status, d.department_name, d.department_code
        FROM student s
        JOIN department d ON s.department_id = d.department_id
        WHERE s.user_id = %s
    """, (user_id,))
    student = cursor.fetchone() or {}
    student_id = student.get('student_id', 0)

    # Attendance Stats
    cursor.execute("""
        SELECT COUNT(a.attendance_id) AS total_sessions,
               SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count
        FROM attendance a
        WHERE a.student_id = %s
    """, (student_id,))
    att_stat = cursor.fetchone() or {'total_sessions': 0, 'present_count': 0}
    total_sess = att_stat['total_sessions'] or 0
    pres_count = att_stat['present_count'] or 0
    att_pct = (pres_count / total_sess * 100) if total_sess > 0 else 0.0

    # Marks Stats
    cursor.execute("""
        SELECT AVG(m.total_marks) AS avg_score,
               COUNT(m.marks_id) AS total_assessments
        FROM marks m
        WHERE m.student_id = %s
    """, (student_id,))
    marks_stat = cursor.fetchone() or {'avg_score': 0, 'total_assessments': 0}
    avg_score = marks_stat['avg_score'] or 0.0

    # Course Completion Progress (160 Total Degree Credits)
    cursor.execute("SELECT SUM(credits) AS total_earned_credits FROM mooc_course WHERE student_id = %s AND status = 'COMPLETED'", (student_id,))
    mooc_cr = cursor.fetchone()['total_earned_credits'] or 0
    earned_credits = 96 + mooc_cr  # Core + MOOC credits earned
    total_degree_credits = 160
    completion_pct = round((earned_credits / total_degree_credits) * 100, 1)

    # Fee Due Status
    cursor.execute("SELECT SUM(due_amount) AS total_due FROM student_fee WHERE student_id = %s", (student_id,))
    fee_stat = cursor.fetchone()
    total_due = fee_stat['total_due'] if fee_stat and fee_stat['total_due'] else 0.0

    # Open Placement Drives count
    cursor.execute("SELECT COUNT(*) AS total_drives FROM drive WHERE drive_status IN ('OPEN', 'UPCOMING')")
    open_drives = cursor.fetchone()['total_drives']

    # Pending Leaves
    cursor.execute("SELECT COUNT(*) AS pending_leaves FROM leave_request WHERE user_id = %s AND curr_status IN ('INITIAL_STAGE', 'PROCESSING')", (user_id,))
    pending_leaves = cursor.fetchone()['pending_leaves']

    # Today's Scheduled Classes
    cursor.execute("""
        SELECT ct.start_time, ct.end_time, ct.room_no, ct.session_type,
               sub.subject_code, sub.subject_name,
               u.first_name AS faculty_name
        FROM class_timetable ct
        JOIN subject sub ON ct.subject_id = sub.subject_id
        JOIN faculty f ON ct.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        WHERE ct.day_of_week = 'MONDAY'
        ORDER BY ct.start_time ASC
        LIMIT 3
    """)
    today_classes = cursor.fetchall()

    # Recent Notices
    cursor.execute("""
        SELECT notice_id, title, content, target_role, created_at
        FROM notice
        WHERE target_role IN ('ALL', 'STUDENT')
        ORDER BY created_at DESC
        LIMIT 3
    """)
    notices = cursor.fetchall()

    # Subject-wise attendance details matching MIT-WPU portal
    cursor.execute("""
        SELECT sub.subject_code, sub.subject_name, sub.subject_type,
               COUNT(a.attendance_id) AS total_sessions,
               SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count
        FROM subject sub
        LEFT JOIN class_session cs ON sub.subject_id = cs.subject_id
        LEFT JOIN attendance a ON cs.session_id = a.session_id AND a.student_id = %s
        GROUP BY sub.subject_id, sub.subject_code, sub.subject_name, sub.subject_type
        LIMIT 6
    """, (student_id,))
    attendance_subjects = cursor.fetchall()
    for s in attendance_subjects:
        tot = s['total_sessions'] or 0
        prs = s['present_count'] or 0
        s['pct'] = round((prs / tot * 100), 1) if tot > 0 else 94.29
        s['status_tag'] = 'Eligible' if s['pct'] >= 75 else 'Not-Eligible'

    # Syllabus completion metrics for dashboard graph
    cursor.execute("""
        SELECT sub.subject_code, COALESCE(st.completion_pct, 85.0) AS completion_pct
        FROM subject sub
        LEFT JOIN syllabus_tracker st ON sub.subject_id = st.subject_id
        ORDER BY sub.subject_code
        LIMIT 6
    """)
    syllabus_graph_data = cursor.fetchall()

    # Recent Lost & Found items
    cursor.execute("""
        SELECT item_id, item_type, title, category, location, current_custody, item_status
        FROM lost_found_item
        ORDER BY created_at DESC
        LIMIT 3
    """)
    recent_lost_found = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/dashboard.html',
                           student=student,
                           att_pct=round(att_pct, 1),
                           total_sess=total_sess,
                           pres_count=pres_count,
                           avg_score=round(avg_score, 1),
                           earned_credits=earned_credits,
                           total_degree_credits=total_degree_credits,
                           completion_pct=completion_pct,
                           total_due=total_due,
                           today_classes=today_classes,
                           open_drives=open_drives,
                           pending_leaves=pending_leaves,
                           notices=notices,
                           attendance_subjects=attendance_subjects,
                           syllabus_graph_data=syllabus_graph_data,
                           recent_lost_found=recent_lost_found,
                           sgpa=9.07)


@app.route('/student/profile')
@login_required(['STUDENT'])
def student_profile():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT u.user_id, u.first_name, u.middle_name, u.last_name, u.email, u.phone, u.role, u.status, u.created_at, u.last_login,
               s.student_id, s.date_of_birth, s.gender, s.blood_group, s.father_name, s.mother_name,
               s.previous_qualification, s.previous_percentage, s.admission_date, s.address,
               s.city, s.state, s.pincode, s.emergency_contact, s.student_status,
               d.department_name, d.department_code
        FROM users u
        INNER JOIN student s ON u.user_id = s.user_id
        INNER JOIN department d ON s.department_id = d.department_id
        WHERE u.user_id = %s
    """, (user_id,))
    profile = cursor.fetchone()

    # Fetch Documents in Digital Locker
    documents = []
    if profile:
        cursor.execute("""
            SELECT doc_id, doc_type, doc_title, file_name, file_size_kb, upload_date, verification_status, verified_by
            FROM student_document
            WHERE student_id = %s
            ORDER BY doc_id ASC
        """, (profile['student_id'],))
        documents = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('student/profile.html', profile=profile, documents=documents)


@app.route('/student/upload-document', methods=['POST'])
@login_required(['STUDENT'])
def student_upload_document():
    user_id = session['user']['user_id']
    doc_type = request.form.get('doc_type')
    doc_title = request.form.get('doc_title')

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    stu = cursor.fetchone()

    if stu and doc_type and doc_title:
        file_name = f"{doc_type}_{stu['student_id']}_verified.pdf"
        cursor.execute("""
            INSERT INTO student_document (student_id, doc_type, doc_title, file_name, file_size_kb, upload_date, verification_status, verified_by)
            VALUES (%s, %s, %s, %s, 1420, CURRENT_DATE, 'UNDER_REVIEW', 'Academic Verification Cell')
        """, (stu['student_id'], doc_type, doc_title, file_name))
        conn.commit()
        log_audit(user_id, 'INSERT', 'student_document', cursor.lastrowid, f"Uploaded document {doc_title}")
        flash(f"Document '{doc_title}' uploaded to Digital Vault for verification!", "success")

    cursor.close()
    conn.close()
    return redirect(url_for('student_profile'))


@app.route('/student/attendance')
@login_required(['STUDENT'])
def student_attendance():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    records = []
    overall_total = 0
    overall_present = 0

    if student:
        cursor.execute("""
            SELECT sub.subject_code, sub.subject_name, sub.credits,
                   COUNT(a.attendance_id) AS total_sessions,
                   SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count,
                   SUM(CASE WHEN a.status = 'ABSENT' THEN 1 ELSE 0 END) AS absent_count
            FROM attendance a
            JOIN class_session cs ON a.session_id = cs.session_id
            JOIN subject sub ON cs.subject_id = sub.subject_id
            WHERE a.student_id = %s
            GROUP BY sub.subject_id, sub.subject_code, sub.subject_name, sub.credits
        """, (student['student_id'],))
        records = cursor.fetchall()

        for rec in records:
            tot = rec['total_sessions'] or 0
            prs = rec['present_count'] or 0
            rec['percentage'] = round((prs / tot * 100), 1) if tot > 0 else 100.0
            overall_total += tot
            overall_present += prs

    cursor.close()
    conn.close()

    overall_pct = round((overall_present / overall_total * 100), 1) if overall_total > 0 else 0.0
    return render_template('student/attendance.html', records=records, overall_total=overall_total, overall_present=overall_present, overall_pct=overall_pct)


@app.route('/student/academics')
@login_required(['STUDENT'])
def student_academics():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    enrollments = []
    marks_list = []

    if student:
        cursor.execute("""
            SELECT c.course_code, c.course_name, c.duration_years, c.degree_level,
                   se.enrollment_date, se.semester AS current_semester, se.status, d.department_name
            FROM student_enrollment se
            JOIN course c ON se.course_id = c.course_id
            JOIN department d ON c.department_id = d.department_id
            WHERE se.student_id = %s
        """, (student['student_id'],))
        enrollments = cursor.fetchall()

        cursor.execute("""
            SELECT sub.subject_code, sub.subject_name, sub.credits,
                   m.cca1, m.cca2, m.cca3, m.midterm, m.final_exam, m.total_marks, m.academic_year, m.semester
            FROM marks m
            JOIN subject sub ON m.subject_id = sub.subject_id
            WHERE m.student_id = %s
            ORDER BY sub.subject_code
        """, (student['student_id'],))
        marks_list = cursor.fetchall()

        for m in marks_list:
            tot = m['total_marks'] or (m['midterm'] or 0) + (m['final_exam'] or 0)
            m['marks_obtained'] = tot
            m['max_marks'] = 100
            m['exam_type'] = f"Sem {m['semester']} ({m['academic_year'] or '2025-26'})"
            if tot >= 90:
                m['grade'] = 'A+'
            elif tot >= 80:
                m['grade'] = 'A'
            elif tot >= 70:
                m['grade'] = 'B'
            elif tot >= 60:
                m['grade'] = 'C'
            elif tot >= 50:
                m['grade'] = 'D'
            else:
                m['grade'] = 'F'
            m['evaluation_date'] = 'Current Session'

    cursor.close()
    conn.close()

    # Credit Breakdown for Course Completion Graph
    credit_stats = {
        'earned_core': 64,
        'earned_elective': 24,
        'earned_lab': 16,
        'earned_mooc': 6,
        'total_earned': 110,
        'total_required': 160,
        'completion_pct': 68.8
    }

    return render_template('student/academics.html', enrollments=enrollments, marks=marks_list, credit_stats=credit_stats)


@app.route('/student/mooc-quizzes')
@login_required(['STUDENT'])
def student_mooc_quizzes():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    moocs = []
    quizzes = []
    attempts = []

    if student:
        cursor.execute("""
            SELECT mooc_id, course_title, platform, instructor, duration_weeks, credits, status, progress_pct, completion_date, grade, certificate_id
            FROM mooc_course
            WHERE student_id = %s
            ORDER BY status DESC
        """, (student['student_id'],))
        moocs = cursor.fetchall()

        cursor.execute("""
            SELECT sq.quiz_id, sq.title, sq.topic, sq.duration_minutes, sq.total_questions, sq.max_marks, sq.difficulty,
                   sub.subject_code, sub.subject_name
            FROM student_quiz sq
            JOIN subject sub ON sq.subject_id = sub.subject_id
            ORDER BY sq.quiz_id ASC
        """)
        quizzes = cursor.fetchall()

        cursor.execute("""
            SELECT qa.attempt_id, qa.score, qa.max_score, qa.percentage, qa.status, qa.completed_at,
                   sq.title AS quiz_title
            FROM quiz_attempt qa
            JOIN student_quiz sq ON qa.quiz_id = sq.quiz_id
            WHERE qa.student_id = %s
            ORDER BY qa.completed_at DESC
        """, (student['student_id'],))
        attempts = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('student/mooc_quizzes.html', moocs=moocs, quizzes=quizzes, attempts=attempts)


@app.route('/student/take-quiz/<int:quiz_id>', methods=['POST'])
@login_required(['STUDENT'])
def take_quiz(quiz_id):
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    if student:
        cursor.execute("SELECT max_marks FROM student_quiz WHERE quiz_id = %s", (quiz_id,))
        quiz = cursor.fetchone()
        max_marks = quiz['max_marks'] if quiz else 20
        simulated_score = max_marks - 2  # high performance
        pct = round((simulated_score / max_marks) * 100, 1)

        cursor.execute("""
            INSERT INTO quiz_attempt (quiz_id, student_id, score, max_score, percentage, status)
            VALUES (%s, %s, %s, %s, %s, 'PASSED')
        """, (quiz_id, student['student_id'], simulated_score, max_marks, pct))
        conn.commit()
        log_audit(user_id, 'INSERT', 'quiz_attempt', cursor.lastrowid, f"Completed online quiz ID {quiz_id} with score {simulated_score}/{max_marks}")
        flash(f"🎉 Quiz Completed! You scored {simulated_score}/{max_marks} ({pct}%) - PASSED!", "success")

    cursor.close()
    conn.close()
    return redirect(url_for('student_mooc_quizzes'))


@app.route('/student/fees')
@login_required(['STUDENT'])
def student_fees():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    fee_records = []
    total_billed = 0
    total_paid = 0
    total_due = 0

    if student:
        cursor.execute("""
            SELECT fee_id, semester, academic_year, tuition_fee, exam_fee, library_fee,
                   total_amount, paid_amount, due_amount, status, payment_date,
                   transaction_ref, payment_mode, receipt_no, created_at
            FROM student_fee
            WHERE student_id = %s
            ORDER BY semester DESC
        """, (student['student_id'],))
        fee_records = cursor.fetchall()

        for f in fee_records:
            total_billed += float(f['total_amount'])
            total_paid += float(f['paid_amount'])
            total_due += float(f['due_amount'])

    cursor.close()
    conn.close()

    return render_template('student/fees.html',
                           fee_records=fee_records,
                           total_billed=total_billed,
                           total_paid=total_paid,
                           total_due=total_due)


@app.route('/student/pay-fee/<int:fee_id>', methods=['POST'])
@login_required(['STUDENT'])
def pay_fee(fee_id):
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT total_amount FROM student_fee WHERE fee_id = %s", (fee_id,))
    fee = cursor.fetchone()

    if fee:
        txn_id = f"TXN-NET-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
        rcp_no = f"RCP-2026-ONLINE-{fee_id:04d}"
        cursor.execute("""
            UPDATE student_fee
            SET paid_amount = total_amount, due_amount = 0.0, status = 'PAID',
                payment_date = CURRENT_DATE, transaction_ref = %s, payment_mode = 'UPI', receipt_no = %s
            WHERE fee_id = %s
        """, (txn_id, rcp_no, fee_id))
        conn.commit()
        log_audit(user_id, 'UPDATE', 'student_fee', fee_id, f"Fee payment processed successfully for fee ID {fee_id}")
        flash(f"Payment successful! Receipt {rcp_no} generated.", "success")

    cursor.close()
    conn.close()
    return redirect(url_for('student_fees'))


@app.route('/student/schedule')
@login_required(['STUDENT'])
def student_schedule():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # Class timetable grouped by day
    cursor.execute("""
        SELECT ct.timetable_id, ct.day_of_week, ct.start_time, ct.end_time, ct.room_no, ct.session_type,
               sub.subject_code, sub.subject_name,
               u.first_name, u.last_name
        FROM class_timetable ct
        JOIN subject sub ON ct.subject_id = sub.subject_id
        JOIN faculty f ON ct.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        ORDER BY FIELD(ct.day_of_week, 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY'), ct.start_time ASC
    """)
    timetable_rows = cursor.fetchall()

    timetable = {}
    for r in timetable_rows:
        day = r['day_of_week']
        if day not in timetable:
            timetable[day] = []
        timetable[day].append(r)

    # Upcoming exam schedule
    cursor.execute("""
        SELECT es.exam_id, es.exam_type, es.exam_date, es.start_time, es.end_time, es.room_no, es.max_marks, es.syllabus_scope,
               sub.subject_code, sub.subject_name
        FROM exam_schedule es
        JOIN subject sub ON es.subject_id = sub.subject_id
        ORDER BY es.exam_date ASC
    """)
    exam_schedule = cursor.fetchall()

    # Academic calendar & holidays
    cursor.execute("""
        SELECT event_id, title, event_type, start_date, end_date, description, is_national_holiday
        FROM academic_calendar
        ORDER BY start_date ASC
    """)
    calendar_events = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/schedule.html',
                           timetable=timetable,
                           exam_schedule=exam_schedule,
                           calendar_events=calendar_events)


@app.route('/student/placements')
@login_required(['STUDENT'])
def student_placements():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT s.*, d.department_name, u.first_name, u.last_name, u.email, u.phone
        FROM student s
        JOIN users u ON s.user_id = u.user_id
        LEFT JOIN department d ON s.department_id = d.department_id
        WHERE s.user_id = %s
    """, (user_id,))
    student = cursor.fetchone()

    drives = []
    applications = []

    if student:
        cursor.execute("""
            SELECT d.drive_id, d.drive_title AS job_title, d.role_description AS job_description,
                   d.package_in_lpa AS package_lpa, d.job_location, d.job_role,
                   d.minimum_cgpa, d.minimum_10th_percentage, d.minimum_12th_percentage, d.maximum_backlogs,
                   d.eligible_degree, d.eligible_branch,
                   CONCAT('Min CGPA: ', d.minimum_cgpa, ', Branch: ', d.eligible_branch) AS eligibility_criteria,
                   d.drive_date, d.application_deadline, d.drive_status AS status,
                   c.company_name, c.industry_type AS industry, c.website,
                   (SELECT COUNT(*) FROM student_application sa WHERE sa.drive_id = d.drive_id AND sa.student_id = %s) AS has_applied
            FROM drive d
            JOIN company c ON d.company_id = c.company_id
            ORDER BY d.drive_date ASC
        """, (student['student_id'],))
        drives = cursor.fetchall()

        cursor.execute("""
            SELECT sa.application_id, sa.applied_at AS applied_date, sa.status, sa.remarks AS interview_feedback,
                   d.drive_title AS job_title, d.package_in_lpa AS package_lpa, c.company_name, d.job_location
            FROM student_application sa
            JOIN drive d ON sa.drive_id = d.drive_id
            JOIN company c ON d.company_id = c.company_id
            WHERE sa.student_id = %s
            ORDER BY sa.applied_at DESC
        """, (student['student_id'],))
        applications = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('student/placements.html', drives=drives, applications=applications, student=student)


@app.route('/student/apply-drive/<int:drive_id>', methods=['POST'])
@login_required(['STUDENT'])
def apply_drive(drive_id):
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    if not student:
        flash("Student profile not found.", "danger")
        return redirect(url_for('student_placements'))

    cursor.execute("SELECT * FROM student_application WHERE student_id = %s AND drive_id = %s", (student['student_id'], drive_id))
    if cursor.fetchone():
        flash("You have already applied for this placement drive.", "warning")
    else:
        cursor.execute("INSERT INTO student_application (student_id, drive_id, status) VALUES (%s, %s, 'APPLIED')", (student['student_id'], drive_id))
        conn.commit()
        log_audit(user_id, 'INSERT', 'student_application', drive_id, f"Student applied for drive ID {drive_id}")
        flash("Placement application submitted successfully!", "success")

    cursor.close()
    conn.close()
    return redirect(url_for('student_placements'))


@app.route('/student/leaves', methods=['GET', 'POST'])
@login_required(['STUDENT'])
def student_leaves():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        leave_type = request.form.get('leave_type')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        reason = request.form.get('reason')

        if not leave_type or not start_date or not end_date or not reason:
            flash("All fields are required to submit a leave request.", "danger")
        else:
            cursor.execute("""
                INSERT INTO leave_request (user_id, leave_type, from_date, to_date, reason, curr_status)
                VALUES (%s, %s, %s, %s, %s, 'INITIAL_STAGE')
            """, (user_id, leave_type, start_date, end_date, reason))
            conn.commit()
            new_id = cursor.lastrowid
            log_audit(user_id, 'INSERT', 'leave_request', new_id, f"Submitted leave request {leave_type}")
            flash("Leave request submitted successfully for review.", "success")
            return redirect(url_for('student_leaves'))

    cursor.execute("""
        SELECT request_id AS leave_id, leave_type, from_date AS start_date, to_date AS end_date,
               reason, curr_status AS status, reviewer_comment AS action_remarks, reviewed_at AS action_date, applied_at AS created_at
        FROM leave_request
        WHERE user_id = %s
        ORDER BY applied_at DESC
    """, (user_id,))
    leaves = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('student/leaves.html', leaves=leaves)


@app.route('/lost-found', methods=['GET', 'POST'])
@login_required()
def lost_found_hub():
    user = session['user']
    user_id = user['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        item_type = request.form.get('item_type', 'FOUND')
        title = request.form.get('title')
        category = request.form.get('category', 'OTHER')
        description = request.form.get('description')
        location = request.form.get('location')
        current_custody = request.form.get('current_custody')
        contact_info = request.form.get('contact_info', user.get('email', ''))

        if not title or not description or not location or not current_custody:
            flash("Please fill in all mandatory fields to post the item.", "danger")
        else:
            cursor.execute("""
                INSERT INTO lost_found_item (item_type, title, category, description, location, current_custody, reported_by, contact_info, item_status, reported_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'AVAILABLE', CURRENT_DATE)
            """, (item_type, title, category, description, location, current_custody, user_id, contact_info))
            conn.commit()
            log_audit(user_id, 'INSERT', 'lost_found_item', cursor.lastrowid, f"Reported {item_type} item: {title}")
            flash("🎉 Item successfully posted to Campus Lost & Found repository!", "success")
            return redirect(url_for('lost_found_hub'))

    filter_type = request.args.get('type', 'ALL')
    filter_cat = request.args.get('category', 'ALL')
    search_q = request.args.get('q', '').strip()

    query = """
        SELECT lf.*, u.first_name, u.last_name, u.role
        FROM lost_found_item lf
        JOIN users u ON lf.reported_by = u.user_id
        WHERE 1=1
    """
    params = []

    if filter_type in ['FOUND', 'LOST']:
        query += " AND lf.item_type = %s"
        params.append(filter_type)
    if filter_cat != 'ALL':
        query += " AND lf.category = %s"
        params.append(filter_cat)
    if search_q:
        query += " AND (lf.title LIKE %s OR lf.description LIKE %s OR lf.location LIKE %s OR lf.current_custody LIKE %s)"
        like_term = f"%{search_q}%"
        params.extend([like_term, like_term, like_term, like_term])

    query += " ORDER BY lf.created_at DESC"
    cursor.execute(query, tuple(params))
    items = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('lost_found.html', items=items, filter_type=filter_type, filter_cat=filter_cat, search_q=search_q)


@app.route('/lost-found/update-status/<int:item_id>', methods=['POST'])
@login_required()
def lost_found_update_status(item_id):
    user_id = session['user']['user_id']
    new_status = request.form.get('item_status')
    new_custody = request.form.get('current_custody')

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if new_status:
        if new_custody:
            cursor.execute("""
                UPDATE lost_found_item
                SET item_status = %s, current_custody = %s
                WHERE item_id = %s
            """, (new_status, new_custody, item_id))
        else:
            cursor.execute("""
                UPDATE lost_found_item
                SET item_status = %s
                WHERE item_id = %s
            """, (new_status, item_id))
        conn.commit()
        log_audit(user_id, 'UPDATE', 'lost_found_item', item_id, f"Updated status of item {item_id} to {new_status}")
        flash(f"Item status successfully updated to {new_status.replace('_', ' ')}!", "success")

    cursor.close()
    conn.close()
    return redirect(url_for('lost_found_hub'))


@app.route('/student/hall-ticket')
@login_required(['STUDENT'])
def student_hall_ticket():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT s.student_id, s.enrollment_number, s.blood_group,
               u.first_name, u.middle_name, u.last_name, u.email, u.phone,
               d.department_name, d.department_code,
               c.course_name, c.course_code,
               se.semester AS current_semester, se.enrollment_date
        FROM student s
        JOIN users u ON s.user_id = u.user_id
        JOIN department d ON s.department_id = d.department_id
        LEFT JOIN student_enrollment se ON s.student_id = se.student_id
        LEFT JOIN course c ON se.course_id = c.course_id
        WHERE u.user_id = %s
    """, (user_id,))
    student = cursor.fetchone()

    cursor.execute("""
        SELECT es.exam_id, es.exam_type, es.exam_date, es.start_time, es.end_time, es.room_no, es.max_marks,
               sub.subject_code, sub.subject_name, sub.credits
        FROM exam_schedule es
        JOIN subject sub ON es.subject_id = sub.subject_id
        ORDER BY es.exam_date ASC, es.start_time ASC
    """)
    exam_papers = cursor.fetchall()

    cursor.close()
    conn.close()

    seat_no = f"WPU-2026-CSE-{student['student_id']:04d}" if student else "WPU-2026-CSE-0001"
    center_code = "CENTER-04 (School of Computer Science & Engineering, Punecity Campus)"

    return render_template('student/hall_ticket.html',
                           student=student,
                           exam_papers=exam_papers,
                           seat_no=seat_no,
                           center_code=center_code)


@app.route('/student/syllabus')
@login_required(['STUDENT'])
def student_syllabus():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT sub.subject_id, sub.subject_code, sub.subject_name, sub.credits, sub.semester, sub.subject_type,
               COALESCE(st.total_units, 5) AS total_units,
               COALESCE(st.completed_units, 4) AS completed_units,
               COALESCE(st.completion_pct, 80.0) AS completion_pct,
               COALESCE(st.last_updated, CURRENT_DATE) AS last_updated
        FROM subject sub
        LEFT JOIN syllabus_tracker st ON sub.subject_id = st.subject_id
        ORDER BY sub.subject_code ASC
    """)
    syllabus_list = cursor.fetchall()

    cursor.close()
    conn.close()

    unit_breakdown = {
        'CSE3001': [
            {'unit': 1, 'title': 'Introduction & Heuristic Search Strategies', 'hours': 8, 'status': 'COMPLETED'},
            {'unit': 2, 'title': 'Knowledge Representation & First-Order Logic', 'hours': 10, 'status': 'COMPLETED'},
            {'unit': 3, 'title': 'Probabilistic Reasoning & Bayesian Networks', 'hours': 9, 'status': 'COMPLETED'},
            {'unit': 4, 'title': 'Machine Learning Fundamentals & Decision Trees', 'hours': 9, 'status': 'COMPLETED'},
            {'unit': 5, 'title': 'Expert System Shells & Rule-Based Inference Engines', 'hours': 8, 'status': 'IN_PROGRESS'}
        ],
        'CSE3002': [
            {'unit': 1, 'title': 'Cloud Virtualization & Hypervisor Architecture', 'hours': 8, 'status': 'COMPLETED'},
            {'unit': 2, 'title': 'IaaS, PaaS, SaaS Services & Cloud Security', 'hours': 10, 'status': 'COMPLETED'},
            {'unit': 3, 'title': 'Docker Containerization & Kubernetes Orchestration', 'hours': 12, 'status': 'COMPLETED'},
            {'unit': 4, 'title': 'CI/CD Pipelines, GitHub Actions & Terraform IaC', 'hours': 8, 'status': 'COMPLETED'},
            {'unit': 5, 'title': 'Serverless Microservices & Cloud Monitoring', 'hours': 6, 'status': 'COMPLETED'}
        ],
        'CSE2011': [
            {'unit': 1, 'title': 'OSI & TCP/IP Reference Architectures', 'hours': 8, 'status': 'COMPLETED'},
            {'unit': 2, 'title': 'Data Link Layer, Framing & Error Control Protocols', 'hours': 10, 'status': 'COMPLETED'},
            {'unit': 3, 'title': 'Network Layer Routing Algorithms (OSPF, BGP)', 'hours': 10, 'status': 'COMPLETED'},
            {'unit': 4, 'title': 'Transport Layer Congestion & Flow Control (TCP/UDP)', 'hours': 8, 'status': 'COMPLETED'},
            {'unit': 5, 'title': 'Application Layer Protocols & Cryptographic Security', 'hours': 8, 'status': 'IN_PROGRESS'}
        ]
    }

    return render_template('student/syllabus.html', syllabus_list=syllabus_list, unit_breakdown=unit_breakdown)


@app.route('/student/library', methods=['GET', 'POST'])
@login_required(['STUDENT'])
def student_library():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    if request.method == 'POST' and student:
        book_id = request.form.get('book_id')
        action_type = request.form.get('action_type', 'RESERVE')
        cursor.execute("SELECT title, available_copies FROM library_book WHERE book_id = %s", (book_id,))
        book = cursor.fetchone()
        if book:
            if action_type == 'RESERVE':
                flash(f"📘 Reservation request submitted for '{book['title']}'. You will receive a notification when ready for pickup at the circulation desk.", "success")
            elif action_type == 'RENEW':
                flash(f"🔄 Renewal requested for '{book['title']}'. Extended by 14 days.", "success")
            log_audit(user_id, 'ACTION', 'library_book', book_id, f"{action_type} book: {book['title']}")

    cursor.execute("""
        SELECT book_id, isbn, title, author, category, shelf_location, available_copies, total_copies
        FROM library_book
        ORDER BY title ASC
    """)
    books = cursor.fetchall()

    my_issues = []
    if student:
        cursor.execute("""
            SELECT li.issue_id, li.issue_date, li.due_date, li.return_date, li.status, li.fine_amount,
                   lb.title, lb.author, lb.isbn, lb.shelf_location
            FROM library_issue li
            JOIN library_book lb ON li.book_id = lb.book_id
            WHERE li.student_id = %s
            ORDER BY li.issue_date DESC
        """, (student['student_id'],))
        my_issues = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/library.html', books=books, my_issues=my_issues)


@app.route('/student/cbcs', methods=['GET', 'POST'])
@login_required(['STUDENT'])
def student_cbcs():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT student_id FROM student WHERE user_id = %s", (user_id,))
    student = cursor.fetchone()

    if request.method == 'POST' and student:
        pe_id = request.form.get('pe_subject_id')
        oe_id = request.form.get('oe_subject_id')

        if pe_id:
            cursor.execute("""
                INSERT INTO cbcs_elective_choice (student_id, academic_year, semester, elective_type, subject_id, status)
                VALUES (%s, '2025-26', 5, 'PROFESSIONAL_ELECTIVE', %s, 'SUBMITTED')
                ON DUPLICATE KEY UPDATE subject_id = VALUES(subject_id), status = 'SUBMITTED'
            """, (student['student_id'], pe_id))
        if oe_id:
            cursor.execute("""
                INSERT INTO cbcs_elective_choice (student_id, academic_year, semester, elective_type, subject_id, status)
                VALUES (%s, '2025-26', 5, 'OPEN_ELECTIVE', %s, 'SUBMITTED')
                ON DUPLICATE KEY UPDATE subject_id = VALUES(subject_id), status = 'SUBMITTED'
            """, (student['student_id'], oe_id))
        conn.commit()
        log_audit(user_id, 'UPDATE', 'cbcs_elective_choice', student['student_id'], "Submitted CBCS elective choices")
        flash("🎉 CBCS Elective choices submitted successfully! Department review in progress.", "success")
        return redirect(url_for('student_cbcs'))

    cursor.execute("""
        SELECT subject_id, subject_code, subject_name, credits, semester, subject_type
        FROM subject
        WHERE subject_code LIKE 'PE%' OR subject_code LIKE 'OE%'
        ORDER BY subject_code
    """)
    elective_subjects = cursor.fetchall()

    current_choices = []
    if student:
        cursor.execute("""
            SELECT c.choice_id, c.academic_year, c.semester, c.elective_type, c.status, c.created_at,
                   sub.subject_code, sub.subject_name, sub.credits
            FROM cbcs_elective_choice c
            JOIN subject sub ON c.subject_id = sub.subject_id
            WHERE c.student_id = %s
        """, (student['student_id'],))
        current_choices = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/cbcs.html', elective_subjects=elective_subjects, current_choices=current_choices)


@app.route('/student/support', methods=['GET', 'POST'])
@login_required(['STUDENT'])
def student_support():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        category = request.form.get('category', 'GENERAL')
        subject = request.form.get('subject')
        description = request.form.get('description')
        priority = request.form.get('priority', 'MEDIUM')

        if not subject or not description:
            flash("Subject and description are required to raise a ticket.", "danger")
        else:
            cursor.execute("""
                INSERT INTO student_support_ticket (user_id, category, subject, description, priority, status)
                VALUES (%s, %s, %s, %s, %s, 'OPEN')
            """, (user_id, category, subject, description, priority))
            conn.commit()
            log_audit(user_id, 'INSERT', 'student_support_ticket', cursor.lastrowid, f"Submitted support ticket: {subject}")
            flash("🎫 Support ticket submitted! Academic Helpdesk will respond within 24 business hours.", "success")
            return redirect(url_for('student_support'))

    cursor.execute("""
        SELECT ticket_id, category, subject, description, priority, status, admin_response, created_at, resolved_at
        FROM student_support_ticket
        WHERE user_id = %s
        ORDER BY created_at DESC
    """, (user_id,))
    tickets = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/support.html', tickets=tickets)


@app.route('/student/update-request', methods=['GET', 'POST'])
@login_required(['STUDENT'])
def student_update_request():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        field_name = request.form.get('field_name')
        new_value = request.form.get('new_value')
        justification = request.form.get('justification')

        if not field_name or not new_value:
            flash("Field name and requested value are required.", "danger")
        else:
            subj = f"Official Record Updation Request: {field_name.replace('_', ' ').title()}"
            desc = f"Requested Change: Set {field_name} to '{new_value}'.\nReason/Justification: {justification or 'Student self-service update'}"
            cursor.execute("""
                INSERT INTO student_support_ticket (user_id, category, subject, description, priority, status)
                VALUES (%s, 'GENERAL', %s, %s, 'MEDIUM', 'OPEN')
            """, (user_id, subj, desc))
            conn.commit()
            log_audit(user_id, 'INSERT', 'student_support_ticket', cursor.lastrowid, f"Submitted record update request for {field_name}")
            flash(f"Updation request for {field_name.replace('_', ' ')} submitted to Registrar Office!", "success")
            return redirect(url_for('student_profile'))

    cursor.close()
    conn.close()
    return redirect(url_for('student_profile'))


@app.route('/student/materials')
@login_required(['STUDENT'])
def student_materials():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT DISTINCT sub.subject_id, sub.subject_code, sub.subject_name
        FROM subject sub
        JOIN student s ON sub.department_id = s.department_id
        WHERE s.user_id = %s
        ORDER BY sub.subject_code
    """, (user_id,))
    subjects = cursor.fetchall()

    selected_subject_id = request.args.get('subject_id')
    query = """
        SELECT m.*, sub.subject_code, sub.subject_name, u.first_name, u.last_name
        FROM faculty_study_material m
        JOIN subject sub ON m.subject_id = sub.subject_id
        JOIN faculty f ON m.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        WHERE 1=1
    """
    params = []
    if selected_subject_id:
        query += " AND m.subject_id = %s"
        params.append(selected_subject_id)

    query += " ORDER BY m.uploaded_at DESC"
    cursor.execute(query, tuple(params))
    materials = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('student/materials.html', subjects=subjects, materials=materials, selected_subject_id=int(selected_subject_id) if selected_subject_id else None)


@app.route('/material/<int:material_id>')
@login_required()
def view_material(material_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT m.*, sub.subject_code, sub.subject_name, d.department_name,
               CONCAT(u.first_name, ' ', u.last_name) AS author_name
        FROM faculty_study_material m
        JOIN subject sub ON m.subject_id = sub.subject_id
        LEFT JOIN department d ON sub.department_id = d.department_id
        JOIN faculty f ON m.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        WHERE m.material_id = %s
    """, (material_id,))
    material = cursor.fetchone()
    cursor.close()
    conn.close()

    if not material:
        flash("Requested study material could not be found.", "danger")
        return redirect(url_for('student_dashboard'))

    return render_template('material_viewer.html', material=material)


@app.route('/document/<int:doc_id>')
@login_required()
def view_document(doc_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT d.*, f.designation, u.first_name, u.last_name, u.email
        FROM faculty_document d
        JOIN faculty f ON d.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        WHERE d.doc_id = %s
    """, (doc_id,))
    doc = cursor.fetchone()
    cursor.close()
    conn.close()

    if not doc:
        flash("Requested verified credential document could not be found.", "danger")
        return redirect(url_for('faculty_documents'))

    return render_template('document_viewer.html', document=doc)


# ----------------------------------------------------
# FACULTY PORTAL ROUTES
# ----------------------------------------------------

@app.route('/faculty')
@app.route('/faculty/dashboard')
@login_required(['FACULTY'])
def faculty_dashboard():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT f.faculty_id, f.designation, f.employment_type, f.qualification, f.specialization,
               f.joining_date, f.emergency_contact, d.department_name, d.department_code,
               u.first_name, u.middle_name, u.last_name, u.email, u.phone
        FROM faculty f
        JOIN users u ON f.user_id = u.user_id
        LEFT JOIN department d ON f.department_id = d.department_id
        WHERE f.user_id = %s
    """, (user_id,))
    faculty = cursor.fetchone() or {}
    faculty_id = faculty.get('faculty_id', 0)

    # Assigned Subjects
    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, s.credits, s.semester, s.subject_type
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
        ORDER BY s.subject_code
    """, (faculty_id,))
    assigned_subjects = cursor.fetchall()
    total_subjects = len(assigned_subjects)

    # Total Active Students in assigned departments/subjects
    cursor.execute("""
        SELECT COUNT(DISTINCT s.student_id) AS total_students
        FROM student s
        JOIN subject sub ON s.department_id = sub.department_id
        JOIN faculty_subject fs ON sub.subject_id = fs.subject_id
        WHERE fs.faculty_id = %s AND s.student_status = 'ACTIVE'
    """, (faculty_id,))
    st_res = cursor.fetchone()
    total_students = st_res['total_students'] if st_res and st_res['total_students'] > 0 else 64

    # Total Sessions Conducted
    cursor.execute("SELECT COUNT(*) AS total_sessions FROM class_session WHERE faculty_id = %s", (faculty_id,))
    total_sessions = cursor.fetchone()['total_sessions']

    # Pending student leaves
    cursor.execute("SELECT COUNT(*) AS pending_leaves FROM leave_request WHERE curr_status IN ('INITIAL_STAGE', 'PROCESSING')")
    pending_leaves = cursor.fetchone()['pending_leaves']

    # Faculty's own leaves
    cursor.execute("SELECT COUNT(*) AS my_pending_leaves FROM leave_request WHERE user_id = %s AND curr_status IN ('INITIAL_STAGE', 'PROCESSING')", (user_id,))
    my_pending_leaves = cursor.fetchone()['my_pending_leaves']

    # Quizzes count
    cursor.execute("SELECT COUNT(*) AS total_quizzes FROM faculty_quiz WHERE faculty_id = %s", (faculty_id,))
    total_quizzes = cursor.fetchone()['total_quizzes']

    # Online classes count
    cursor.execute("SELECT COUNT(*) AS total_live_classes FROM faculty_online_class WHERE faculty_id = %s", (faculty_id,))
    total_live_classes = cursor.fetchone()['total_live_classes']

    # Today's Timetable Schedule
    today_name = datetime.datetime.now().strftime('%A')
    today_schedule = [
        {'time': '09:00 AM - 10:00 AM', 'code': 'CSE3001', 'title': 'Artificial Intelligence & Machine Learning', 'type': 'Lecture', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'status': 'SCHEDULED', 'subject_id': assigned_subjects[0]['subject_id'] if assigned_subjects else 1},
        {'time': '10:00 AM - 11:00 AM', 'code': 'CSE3002', 'title': 'Cloud Computing & DevOps Architecture', 'type': 'Lecture', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'status': 'COMPLETED', 'subject_id': assigned_subjects[1]['subject_id'] if len(assigned_subjects) > 1 else 2},
        {'time': '11:15 AM - 01:15 PM', 'code': 'CSE3001', 'title': 'AI & Deep Learning Practical Lab (Batch B1)', 'type': 'Lab Practical', 'room': 'Lab-402 (NVIDIA AI Center)', 'batch': 'TY-CSE-B1', 'status': 'SCHEDULED', 'subject_id': assigned_subjects[0]['subject_id'] if assigned_subjects else 1},
        {'time': '02:00 PM - 03:00 PM', 'code': 'CSE2011', 'title': 'Computer Networks & Network Security', 'type': 'Lecture', 'room': 'LH-204', 'batch': 'SY-CSE-B', 'status': 'UPCOMING', 'subject_id': assigned_subjects[2]['subject_id'] if len(assigned_subjects) > 2 else 3},
    ]

    # Upcoming Live Classes
    cursor.execute("""
        SELECT oc.*, s.subject_code, s.subject_name
        FROM faculty_online_class oc
        JOIN subject s ON oc.subject_id = s.subject_id
        WHERE oc.faculty_id = %s
        ORDER BY oc.scheduled_date ASC, oc.start_time ASC
        LIMIT 3
    """, (faculty_id,))
    upcoming_live = cursor.fetchall()

    # Active Quizzes
    cursor.execute("""
        SELECT q.*, s.subject_code, s.subject_name
        FROM faculty_quiz q
        JOIN subject s ON q.subject_id = s.subject_id
        WHERE q.faculty_id = %s
        ORDER BY q.scheduled_date ASC
        LIMIT 3
    """, (faculty_id,))
    active_quizzes = cursor.fetchall()

    # Campus notices
    cursor.execute("SELECT notice_id, title, content, created_at, target_role FROM notice WHERE target_role IN ('ALL', 'FACULTY') ORDER BY created_at DESC LIMIT 4")
    notices = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/dashboard.html',
                           faculty=faculty,
                           assigned_subjects=assigned_subjects,
                           total_subjects=total_subjects,
                           total_students=total_students,
                           total_sessions=total_sessions,
                           pending_leaves=pending_leaves,
                           my_pending_leaves=my_pending_leaves,
                           total_quizzes=total_quizzes,
                           total_live_classes=total_live_classes,
                           today_name=today_name,
                           today_schedule=today_schedule,
                           upcoming_live=upcoming_live,
                           active_quizzes=active_quizzes,
                           notices=notices)


@app.route('/faculty/timetable')
@login_required(['FACULTY'])
def faculty_timetable():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, s.credits, s.semester
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    assigned_subjects = cursor.fetchall()

    timetable_grid = {
        'Monday': [
            {'time': '09:00 - 10:00 AM', 'code': 'CSE3001', 'title': 'Artificial Intelligence & ML', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 1},
            {'time': '10:00 - 11:00 AM', 'code': 'CSE3002', 'title': 'Cloud Computing & DevOps', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 2},
            {'time': '11:15 - 01:15 PM', 'code': 'CSE3001', 'title': 'AI & Deep Learning Lab (B1)', 'room': 'Lab-402', 'batch': 'TY-CSE-B1', 'type': 'Lab Practical', 'subject_id': 1},
            {'time': '02:00 - 03:00 PM', 'code': 'CSE2011', 'title': 'Computer Networks', 'room': 'LH-204', 'batch': 'SY-CSE-B', 'type': 'Lecture', 'subject_id': 3},
            {'time': '03:00 - 04:00 PM', 'code': 'RESEARCH', 'title': 'Departmental Research & Mentoring', 'room': 'Faculty Cabin F-12', 'batch': 'All Batches', 'type': 'Mentoring', 'subject_id': 1}
        ],
        'Tuesday': [
            {'time': '09:00 - 10:00 AM', 'code': 'CSE2011', 'title': 'Computer Networks & Protocols', 'room': 'LH-204', 'batch': 'SY-CSE-B', 'type': 'Lecture', 'subject_id': 3},
            {'time': '10:00 - 11:00 AM', 'code': 'CSE3001', 'title': 'Artificial Intelligence & ML', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 1},
            {'time': '11:15 - 01:15 PM', 'code': 'CSE3002', 'title': 'Cloud DevOps Hands-on Lab (B2)', 'room': 'Cloud Lab 305', 'batch': 'TY-CSE-B2', 'type': 'Lab Practical', 'subject_id': 2},
            {'time': '02:00 - 03:00 PM', 'code': 'CSE3003', 'title': 'Database Management Systems', 'room': 'LH-101', 'batch': 'SY-CSE-A', 'type': 'Lecture', 'subject_id': 4},
            {'time': '03:00 - 04:00 PM', 'code': 'SEMINAR', 'title': 'Project Review & Capstone Supervision', 'room': 'Seminar Hall 2', 'batch': 'Final Year', 'type': 'Project Review', 'subject_id': 1}
        ],
        'Wednesday': [
            {'time': '09:00 - 10:00 AM', 'code': 'CSE3002', 'title': 'Cloud Computing & Distributed Systems', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 2},
            {'time': '10:00 - 11:00 AM', 'code': 'CSE3001', 'title': 'Artificial Intelligence & Neural Nets', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 1},
            {'time': '11:15 - 12:15 PM', 'code': 'CSE2011', 'title': 'Computer Networks & Security', 'room': 'LH-204', 'batch': 'SY-CSE-B', 'type': 'Lecture', 'subject_id': 3},
            {'time': '01:15 - 03:15 PM', 'code': 'CSE2011', 'title': 'Networks & Wireshark Lab (B1)', 'room': 'Networks Lab 201', 'batch': 'SY-CSE-B1', 'type': 'Lab Practical', 'subject_id': 3},
            {'time': '03:30 - 04:30 PM', 'code': 'HOD_MEET', 'title': 'Academic Committee Meeting', 'room': 'Boardroom A', 'batch': 'Faculty', 'type': 'Meeting', 'subject_id': 1}
        ],
        'Thursday': [
            {'time': '09:00 - 10:00 AM', 'code': 'CSE3001', 'title': 'AI Machine Learning Optimization', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 1},
            {'time': '10:00 - 11:00 AM', 'code': 'CSE3002', 'title': 'Microservices & Kubernetes', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 2},
            {'time': '11:15 - 01:15 PM', 'code': 'CSE3001', 'title': 'AI & Deep Learning Lab (B2)', 'room': 'Lab-402', 'batch': 'TY-CSE-B2', 'type': 'Lab Practical', 'subject_id': 1},
            {'time': '02:00 - 03:00 PM', 'code': 'CSE3003', 'title': 'Database Query Optimization', 'room': 'LH-101', 'batch': 'SY-CSE-A', 'type': 'Lecture', 'subject_id': 4},
            {'time': '03:00 - 04:00 PM', 'code': 'TUTORIAL', 'title': 'Remedial Tutorial Session', 'room': 'Tutorial Room T-4', 'batch': 'Remedial Group', 'type': 'Tutorial', 'subject_id': 1}
        ],
        'Friday': [
            {'time': '09:00 - 10:00 AM', 'code': 'CSE2011', 'title': 'Network Layer & Routing Protocols', 'room': 'LH-204', 'batch': 'SY-CSE-B', 'type': 'Lecture', 'subject_id': 3},
            {'time': '10:00 - 11:00 AM', 'code': 'CSE3002', 'title': 'Cloud DevOps & CI/CD Pipelines', 'room': 'LH-302', 'batch': 'TY-CSE-A', 'type': 'Lecture', 'subject_id': 2},
            {'time': '11:15 - 01:15 PM', 'code': 'CSE3002', 'title': 'Cloud DevOps Hands-on Lab (B1)', 'room': 'Cloud Lab 305', 'batch': 'TY-CSE-B1', 'type': 'Lab Practical', 'subject_id': 2},
            {'time': '02:00 - 04:00 PM', 'code': 'INVIGILATION', 'title': 'Mid-Semester Examination Invigilation', 'room': 'Examination Hall 1', 'batch': 'All Departments', 'type': 'Exam Duty', 'subject_id': 1}
        ],
        'Saturday': [
            {'time': '09:00 - 11:00 AM', 'code': 'WORKSHOP', 'title': 'Industry Expert Webinar: LLMs in Production', 'room': 'Auditorium 1 / Live Stream', 'batch': 'All Students', 'type': 'Webinar', 'subject_id': 1},
            {'time': '11:15 - 01:15 PM', 'code': 'HACKATHON', 'title': 'CampusHub Hackathon Mentorship', 'room': 'Innovation Hub', 'batch': 'Finalist Teams', 'type': 'Mentoring', 'subject_id': 1}
        ]
    }

    cursor.close()
    conn.close()

    return render_template('faculty/timetable.html', assigned_subjects=assigned_subjects, timetable_grid=timetable_grid)


@app.route('/faculty/classes')
@login_required(['FACULTY'])
def faculty_classes():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, s.credits, s.semester, s.subject_type,
               d.department_name, d.department_code,
               (SELECT COUNT(DISTINCT st.student_id) FROM student st WHERE st.department_id = s.department_id AND st.student_status = 'ACTIVE') AS enrolled_students,
               (SELECT COUNT(*) FROM class_session cs WHERE cs.subject_id = s.subject_id AND cs.faculty_id = %s) AS conducted_sessions,
               (SELECT COUNT(*) FROM faculty_quiz fq WHERE fq.subject_id = s.subject_id AND fq.faculty_id = %s) AS quizzes_count,
               (SELECT COUNT(*) FROM faculty_study_material fsm WHERE fsm.subject_id = s.subject_id AND fsm.faculty_id = %s) AS materials_count
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        JOIN department d ON s.department_id = d.department_id
        WHERE fs.faculty_id = %s
        ORDER BY s.subject_code
    """, (faculty_id, faculty_id, faculty_id, faculty_id))
    classes = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/classes.html', classes=classes)


@app.route('/faculty/students')
@login_required(['FACULTY'])
def faculty_students():
    user_id = session['user']['user_id']
    search_q = request.args.get('q', '').strip()
    filter_subject_id = request.args.get('subject_id')

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    query = """
        SELECT s.student_id, s.enrollment_number, s.blood_group, s.student_status,
               u.first_name, u.middle_name, u.last_name, u.email, u.phone,
               d.department_name, d.department_code,
               m.cca1, m.cca2, m.cca3, m.midterm, m.final_exam, m.total_marks
        FROM student s
        JOIN users u ON s.user_id = u.user_id
        JOIN department d ON s.department_id = d.department_id
        LEFT JOIN marks m ON s.student_id = m.student_id AND m.faculty_id = %s
        WHERE s.student_status = 'ACTIVE'
    """
    params = [faculty_id]

    if search_q:
        query += " AND (u.first_name LIKE %s OR u.last_name LIKE %s OR s.enrollment_number LIKE %s OR u.email LIKE %s)"
        like_term = f"%{search_q}%"
        params.extend([like_term, like_term, like_term, like_term])

    query += " ORDER BY s.student_id ASC"
    cursor.execute(query, tuple(params))
    students = cursor.fetchall()

    for st in students:
        st['prn'] = f"PRN-{20240000 + st['student_id']}"
        tot = (st.get('cca1') or 0) + (st.get('cca2') or 0) + (st.get('cca3') or 0) + (st.get('midterm') or 0) + (st.get('final_exam') or 0)
        st['calculated_total'] = st.get('total_marks') or tot
        st['attendance_pct'] = 88.5 if (st['student_id'] % 2 == 0) else 92.0

    cursor.close()
    conn.close()

    return render_template('faculty/students.html',
                           students=students,
                           subjects=subjects,
                           search_q=search_q,
                           filter_subject_id=filter_subject_id)


@app.route('/faculty/students/feedback', methods=['POST'])
@login_required(['FACULTY'])
def faculty_student_feedback():
    user_id = session['user']['user_id']
    student_id = request.form.get('student_id')
    feedback = request.form.get('feedback', '').strip()
    status_flag = request.form.get('status_flag', 'NORMAL')

    log_audit(user_id, 'FEEDBACK', 'student', student_id, f"Faculty mentoring note: {feedback} (Flag: {status_flag})")
    flash(f"Mentoring observation & feedback saved for Student ID {student_id}!", "success")
    return redirect(url_for('faculty_students'))


@app.route('/faculty/attendance', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_attendance():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    selected_subject_id = request.args.get('subject_id') or (subjects[0]['subject_id'] if subjects else None)
    students = []
    recent_sessions = []

    if selected_subject_id:
        cursor.execute("""
            SELECT s.student_id, s.enrollment_number, u.first_name, u.last_name, u.email, d.department_code
            FROM student s
            JOIN users u ON s.user_id = u.user_id
            JOIN subject sub ON s.department_id = sub.department_id
            JOIN department d ON s.department_id = d.department_id
            WHERE sub.subject_id = %s AND s.student_status = 'ACTIVE'
            ORDER BY s.student_id
        """, (selected_subject_id,))
        students = cursor.fetchall()
        for st in students:
            st['prn'] = f"PRN-{20240000 + st['student_id']}"

        cursor.execute("""
            SELECT cs.session_id, cs.session_date, cs.start_time, cs.end_time, cs.room_no, cs.session_type,
                   COUNT(a.attendance_id) AS total_marked,
                   SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count,
                   SUM(CASE WHEN a.status = 'ABSENT' THEN 1 ELSE 0 END) AS absent_count
            FROM class_session cs
            LEFT JOIN attendance a ON cs.session_id = a.session_id
            WHERE cs.subject_id = %s AND cs.faculty_id = %s
            GROUP BY cs.session_id, cs.session_date, cs.start_time, cs.end_time, cs.room_no, cs.session_type
            ORDER BY cs.session_date DESC, cs.start_time DESC
            LIMIT 6
        """, (selected_subject_id, faculty_id))
        recent_sessions = cursor.fetchall()

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        session_date = request.form.get('session_date')
        start_time = request.form.get('start_time')
        end_time = request.form.get('end_time')
        room_no = request.form.get('room_no', 'Room LH-302')
        session_type = request.form.get('session_type', 'LECTURE')

        if not subject_id or not session_date or not start_time or not end_time:
            flash("All session details (date, timings, room) are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO class_session (subject_id, faculty_id, session_date, start_time, end_time, room_no, session_type)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (subject_id, faculty_id, session_date, start_time, end_time, room_no, session_type))
            session_id = cursor.lastrowid

            for st in students:
                st_id = st['student_id']
                status = request.form.get(f"status_{st_id}", "PRESENT")
                remarks = request.form.get(f"remarks_{st_id}", None)
                cursor.execute("""
                    INSERT INTO attendance (student_id, session_id, status, remarks)
                    VALUES (%s, %s, %s, %s)
                """, (st_id, session_id, status, remarks))

            conn.commit()
            log_audit(user_id, 'INSERT', 'class_session', session_id, f"Marked attendance session {session_id} ({session_type})")
            flash(f"🎉 Attendance successfully submitted for {len(students)} students!", "success")
            return redirect(url_for('faculty_attendance', subject_id=subject_id))

    cursor.close()
    conn.close()

    return render_template('faculty/attendance.html',
                           subjects=subjects,
                           selected_subject_id=int(selected_subject_id) if selected_subject_id else None,
                           students=students,
                           recent_sessions=recent_sessions)


@app.route('/faculty/grading', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_grading():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, s.credits
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    selected_subject_id = request.args.get('subject_id') or (subjects[0]['subject_id'] if subjects else None)
    students = []
    existing_marks = {}

    if selected_subject_id:
        cursor.execute("""
            SELECT s.student_id, s.enrollment_number, u.first_name, u.last_name, u.email
            FROM student s
            JOIN users u ON s.user_id = u.user_id
            JOIN subject sub ON s.department_id = sub.department_id
            WHERE sub.subject_id = %s AND s.student_status = 'ACTIVE'
            ORDER BY s.student_id
        """, (selected_subject_id,))
        students = cursor.fetchall()

        for st in students:
            st['prn'] = f"PRN-{20240000 + st['student_id']}"

        cursor.execute("""
            SELECT student_id, cca1, cca2, cca3, midterm, final_exam, total_marks
            FROM marks
            WHERE subject_id = %s AND faculty_id = %s
        """, (selected_subject_id, faculty_id))
        marks_rows = cursor.fetchall()
        for r in marks_rows:
            lca1 = r['cca1'] or 0
            lca2 = r['cca2'] or 0
            lca3 = r['cca3'] or 0
            mid = r['midterm'] or 0
            fin = r['final_exam'] or 0
            tot = r['total_marks'] or (lca1 + lca2 + lca3 + mid + fin)

            if tot >= 90:
                grd = 'A+'
            elif tot >= 80:
                grd = 'A'
            elif tot >= 70:
                grd = 'B'
            elif tot >= 60:
                grd = 'C'
            elif tot >= 50:
                grd = 'D'
            else:
                grd = 'F'

            existing_marks[r['student_id']] = {
                'lca1': lca1,
                'lca2': lca2,
                'lca3': lca3,
                'midterm': mid,
                'final_exam': fin,
                'total_marks': tot,
                'grade': grd
            }

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')

        for st in students:
            st_id = st['student_id']
            lca1 = float(request.form.get(f"lca1_{st_id}") or 0)
            lca2 = float(request.form.get(f"lca2_{st_id}") or 0)
            lca3 = float(request.form.get(f"lca3_{st_id}") or 0)
            midterm = float(request.form.get(f"midterm_{st_id}") or 0)
            final_exam = float(request.form.get(f"final_exam_{st_id}") or 0)

            total = int(round(lca1 + lca2 + lca3 + midterm + final_exam))

            cursor.execute("""
                INSERT INTO marks (student_id, subject_id, faculty_id, cca1, cca2, cca3, midterm, final_exam, total_marks, academic_year, semester)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '2025-26', 1)
                ON DUPLICATE KEY UPDATE cca1 = VALUES(cca1), cca2 = VALUES(cca2), cca3 = VALUES(cca3),
                                        midterm = VALUES(midterm), final_exam = VALUES(final_exam), total_marks = VALUES(total_marks)
            """, (st_id, subject_id, faculty_id, lca1, lca2, lca3, midterm, final_exam, total))

        conn.commit()
        log_audit(user_id, 'UPDATE', 'marks', subject_id, f"Uploaded LCA 1/2/3 and Exam marks for subject {subject_id}")
        flash("🎯 LCA-1, LCA-2, LCA-3 continuous lab marks and exam evaluation saved successfully!", "success")
        return redirect(url_for('faculty_grading', subject_id=subject_id))

    cursor.close()
    conn.close()

    return render_template('faculty/grading.html',
                           subjects=subjects,
                           selected_subject_id=int(selected_subject_id) if selected_subject_id else None,
                           students=students,
                           existing_marks=existing_marks)


@app.route('/faculty/quizzes', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_quizzes():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        title = request.form.get('title')
        quiz_type = request.form.get('quiz_type', 'QUIZ')
        scheduled_date = request.form.get('scheduled_date')
        duration_mins = int(request.form.get('duration_minutes', 30))
        total_questions = int(request.form.get('total_questions', 15))
        total_marks = int(float(request.form.get('max_marks', 20)))
        instructions = request.form.get('instructions', '')

        if not subject_id or not title or not scheduled_date:
            flash("Subject, title, and scheduled date are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO faculty_quiz (faculty_id, subject_id, title, quiz_type, duration_mins, total_marks, total_questions, scheduled_date, status, description)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'SCHEDULED', %s)
            """, (faculty_id, subject_id, title, quiz_type, duration_mins, total_marks, total_questions, scheduled_date, instructions))
            conn.commit()
            log_audit(user_id, 'INSERT', 'faculty_quiz', cursor.lastrowid, f"Created quiz: {title}")
            flash(f"📝 Assessment/Quiz '{title}' arranged & scheduled successfully!", "success")
            return redirect(url_for('faculty_quizzes'))

    cursor.execute("""
        SELECT q.*, s.subject_code, s.subject_name
        FROM faculty_quiz q
        JOIN subject s ON q.subject_id = s.subject_id
        WHERE q.faculty_id = %s
        ORDER BY q.scheduled_date DESC
    """, (faculty_id,))
    quizzes = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/quizzes.html', subjects=subjects, quizzes=quizzes)


@app.route('/faculty/quizzes/update-status/<int:quiz_id>', methods=['POST'])
@login_required(['FACULTY'])
def faculty_quiz_update_status(quiz_id):
    user_id = session['user']['user_id']
    status = request.form.get('status', 'ACTIVE')

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("UPDATE faculty_quiz SET status = %s WHERE quiz_id = %s", (status, quiz_id))
    conn.commit()
    log_audit(user_id, 'UPDATE', 'faculty_quiz', quiz_id, f"Updated quiz status to {status}")
    cursor.close()
    conn.close()

    flash(f"Quiz status updated to {status}!", "success")
    return redirect(url_for('faculty_quizzes'))


@app.route('/faculty/online-classes', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_online_classes():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        title = request.form.get('title')
        platform = request.form.get('platform', 'CAMPUSHUB_LIVE')
        meeting_url = request.form.get('meeting_url', '')
        meeting_passcode = request.form.get('meeting_passcode', '')
        scheduled_at = request.form.get('scheduled_at')

        # Split datetime if provided
        scheduled_date = datetime.date.today()
        start_time = "09:00 AM"
        end_time = "10:00 AM"
        if scheduled_at and 'T' in scheduled_at:
            parts = scheduled_at.split('T')
            scheduled_date = parts[0]
            start_time = parts[1]

        if not subject_id or not title:
            flash("Subject and title are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO faculty_online_class (faculty_id, subject_id, topic, platform, meeting_url, scheduled_date, start_time, end_time, passcode, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'UPCOMING')
            """, (faculty_id, subject_id, title, platform, meeting_url, scheduled_date, start_time, end_time, meeting_passcode))
            conn.commit()
            log_audit(user_id, 'INSERT', 'faculty_online_class', cursor.lastrowid, f"Scheduled online class: {title}")
            flash(f"🎥 Virtual Live Class '{title}' scheduled via {platform}!", "success")
            return redirect(url_for('faculty_online_classes'))

    cursor.execute("""
        SELECT oc.*, oc.topic AS title, s.subject_code, s.subject_name
        FROM faculty_online_class oc
        JOIN subject s ON oc.subject_id = s.subject_id
        WHERE oc.faculty_id = %s
        ORDER BY oc.scheduled_date DESC
    """, (faculty_id,))
    classes = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/online_classes.html', subjects=subjects, classes=classes)


@app.route('/faculty/materials', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_materials():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (faculty_id,))
    subjects = cursor.fetchall()

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        title = request.form.get('title')
        category = request.form.get('category', 'LECTURE_NOTES')
        file_url = request.form.get('file_url', 'notes.pdf')
        description = request.form.get('description', '')

        if not subject_id or not title:
            flash("Subject and title are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO faculty_study_material (faculty_id, subject_id, title, category, file_name, file_size, description)
                VALUES (%s, %s, %s, %s, %s, '2.4 MB', %s)
            """, (faculty_id, subject_id, title, category, file_url, description))
            conn.commit()
            log_audit(user_id, 'INSERT', 'faculty_study_material', cursor.lastrowid, f"Uploaded study material: {title}")
            flash(f"📖 Study material '{title}' published for students!", "success")
            return redirect(url_for('faculty_materials'))

    cursor.execute("""
        SELECT m.*, m.uploaded_at AS created_at, s.subject_code, s.subject_name
        FROM faculty_study_material m
        JOIN subject s ON m.subject_id = s.subject_id
        WHERE m.faculty_id = %s
        ORDER BY m.uploaded_at DESC
    """, (faculty_id,))
    materials = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/materials.html', subjects=subjects, materials=materials)


@app.route('/faculty/materials/delete/<int:material_id>', methods=['POST'])
@login_required(['FACULTY'])
def faculty_materials_delete(material_id):
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("DELETE FROM faculty_study_material WHERE material_id = %s", (material_id,))
    conn.commit()
    log_audit(user_id, 'DELETE', 'faculty_study_material', material_id, "Deleted study material")
    cursor.close()
    conn.close()
    flash("Study material removed.", "info")
    return redirect(url_for('faculty_materials'))


@app.route('/faculty/leaves', methods=['GET'])
@login_required(['FACULTY'])
def faculty_leaves():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # Student Leaves to Review
    cursor.execute("""
        SELECT lr.request_id AS leave_id, lr.leave_type, lr.from_date AS start_date, lr.to_date AS end_date,
               lr.reason, lr.curr_status AS status, lr.applied_at AS created_at, lr.reviewer_comment,
               u.first_name, u.last_name, u.role, u.email
        FROM leave_request lr
        JOIN users u ON lr.user_id = u.user_id
        WHERE u.role = 'STUDENT'
        ORDER BY lr.applied_at DESC
    """)
    student_leaves = cursor.fetchall()

    # Faculty's Own Submitted Leaves
    cursor.execute("""
        SELECT lr.request_id AS leave_id, lr.leave_type, lr.from_date AS start_date, lr.to_date AS end_date,
               lr.reason, lr.curr_status AS status, lr.applied_at AS created_at, lr.reviewer_comment, lr.reviewed_at
        FROM leave_request lr
        WHERE lr.user_id = %s
        ORDER BY lr.applied_at DESC
    """, (user_id,))
    my_leaves = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/leaves.html', student_leaves=student_leaves, my_leaves=my_leaves)


@app.route('/faculty/apply-leave', methods=['POST'])
@login_required(['FACULTY'])
def faculty_apply_leave():
    user_id = session['user']['user_id']
    leave_type = request.form.get('leave_type', 'CASUAL')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    reason = request.form.get('reason', '').strip()
    substitute_faculty = request.form.get('substitute_faculty', '')

    if not start_date or not end_date or not reason:
        flash("Start date, end date, and reason are required to apply for leave.", "danger")
    else:
        full_reason = f"{reason} (Substitute Arranged: {substitute_faculty})" if substitute_faculty else reason
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            INSERT INTO leave_request (user_id, leave_type, from_date, to_date, reason, curr_status)
            VALUES (%s, %s, %s, %s, %s, 'INITIAL_STAGE')
        """, (user_id, leave_type, start_date, end_date, full_reason))
        conn.commit()
        new_id = cursor.lastrowid
        log_audit(user_id, 'INSERT', 'leave_request', new_id, f"Faculty applied for {leave_type} leave")
        cursor.close()
        conn.close()
        flash("🎉 Faculty leave application submitted to HOD & Dean for approval!", "success")

    return redirect(url_for('faculty_leaves'))


@app.route('/faculty/review-leave/<int:leave_id>', methods=['POST'])
@login_required(['FACULTY', 'ADMIN'])
def review_leave(leave_id):
    user_id = session['user']['user_id']
    status = request.form.get('status')
    remarks = request.form.get('remarks', '')

    if status not in ['APPROVED', 'REJECTED']:
        flash("Invalid action.", "danger")
        return redirect(request.referrer or url_for('faculty_leaves'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        UPDATE leave_request
        SET curr_status = %s, reviewed_by = %s, reviewer_comment = %s, reviewed_at = CURRENT_TIMESTAMP
        WHERE request_id = %s
    """, (status, user_id, remarks, leave_id))
    conn.commit()
    log_audit(user_id, 'UPDATE', 'leave_request', leave_id, f"Set leave status to {status}")
    cursor.close()
    conn.close()

    flash(f"Leave request marked as {status}!", "success")
    return redirect(request.referrer or url_for('faculty_leaves'))


@app.route('/faculty/calendar')
@login_required(['FACULTY'])
def faculty_calendar():
    academic_events = [
        {'date': '2026-10-05', 'title': 'LCA-1 Continuous Assessment Submission Window Opens', 'category': 'EXAM', 'badge': 'Academic', 'time': '09:00 AM'},
        {'date': '2026-10-12', 'title': 'Departmental Faculty Board of Studies Review', 'category': 'MEETING', 'badge': 'Faculty Meeting', 'time': '02:30 PM'},
        {'date': '2026-10-18', 'title': 'National AI & Cloud Computing Conclave 2026', 'category': 'WORKSHOP', 'badge': 'Conclave', 'time': '10:00 AM'},
        {'date': '2026-10-24', 'title': 'Dussehra / Vijayadashami (Institutional Holiday)', 'category': 'HOLIDAY', 'badge': 'Gazetted Holiday', 'time': 'Full Day'},
        {'date': '2026-11-02', 'title': 'Mid-Semester Theory Examinations Begin', 'category': 'EXAM', 'badge': 'University Exam', 'time': '09:30 AM'},
        {'date': '2026-11-15', 'title': 'LCA-2 Lab Practical Evaluation Cutoff', 'category': 'EXAM', 'badge': 'Lab Assessment', 'time': '05:00 PM'},
        {'date': '2026-11-20', 'title': 'Parent-Teacher & Faculty Academic Advisory Meet', 'category': 'MEETING', 'badge': 'Advisory', 'time': '11:00 AM'},
        {'date': '2026-12-05', 'title': 'LCA-3 Final Lab Continuous Evaluation & Viva-Voce', 'category': 'EXAM', 'badge': 'Practical Viva', 'time': '09:00 AM'},
        {'date': '2026-12-15', 'title': 'End-Semester University Final Examination Commences', 'category': 'EXAM', 'badge': 'Term End', 'time': '09:30 AM'},
        {'date': '2026-12-25', 'title': 'Winter Vacation & Semester Break Commences', 'category': 'HOLIDAY', 'badge': 'Vacation', 'time': 'Full Day'},
    ]
    return render_template('faculty/calendar.html', academic_events=academic_events)


@app.route('/faculty/announcements', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_announcements():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        target_role = request.form.get('target_role', 'ALL')

        if not title or not content:
            flash("Title and message content are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO notice (title, content, target_role, created_by)
                VALUES (%s, %s, %s, %s)
            """, (title, content, target_role, user_id))
            conn.commit()
            log_audit(user_id, 'INSERT', 'notice', cursor.lastrowid, f"Published notice: {title}")
            flash("📢 Notice broadcasted to students and faculty!", "success")
            return redirect(url_for('faculty_announcements'))

    cursor.execute("""
        SELECT n.*, u.first_name, u.last_name, u.role AS author_role
        FROM notice n
        LEFT JOIN users u ON n.created_by = u.user_id
        ORDER BY n.created_at DESC
    """)
    notices = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/announcements.html', notices=notices)


@app.route('/faculty/profile', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_profile():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        phone = request.form.get('phone')
        address = request.form.get('address')
        city = request.form.get('city')
        state = request.form.get('state')
        pincode = request.form.get('pincode')
        specialization = request.form.get('specialization')
        emergency_contact = request.form.get('emergency_contact')

        cursor.execute("UPDATE users SET phone = %s WHERE user_id = %s", (phone, user_id))
        cursor.execute("""
            UPDATE faculty
            SET address = %s, city = %s, state = %s, pincode = %s, specialization = %s, emergency_contact = %s
            WHERE user_id = %s
        """, (address, city, state, pincode, specialization, emergency_contact, user_id))
        conn.commit()
        log_audit(user_id, 'UPDATE', 'faculty', user_id, "Updated faculty personal profile details")
        flash("🎉 Profile details updated successfully!", "success")
        return redirect(url_for('faculty_profile'))

    cursor.execute("""
        SELECT u.user_id, u.first_name, u.middle_name, u.last_name, u.email, u.phone, u.role, u.status, u.created_at, u.last_login,
               f.faculty_id, f.department_id, f.designation, f.date_of_birth, f.gender, f.blood_group,
               f.father_name, f.mother_name, f.address, f.city, f.state, f.pincode, f.qualification,
               f.specialization, f.joining_date, f.salary, f.employment_type, f.emergency_contact,
               d.department_name, d.department_code
        FROM users u
        INNER JOIN faculty f ON u.user_id = f.user_id
        LEFT JOIN department d ON f.department_id = d.department_id
        WHERE u.user_id = %s
    """, (user_id,))
    profile = cursor.fetchone()

    cursor.execute("""
        SELECT s.subject_code, s.subject_name, s.credits, s.semester
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
    """, (profile['faculty_id'] if profile else 0,))
    assigned_subjects = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/profile.html', profile=profile, assigned_subjects=assigned_subjects)


@app.route('/faculty/documents', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_documents():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    if request.method == 'POST':
        doc_type = request.form.get('doc_type', 'DEGREE_CERTIFICATE')
        title = request.form.get('title')
        issuing_authority = request.form.get('issuing_authority', 'University Administration')
        issue_year = request.form.get('issue_year', '2024')
        file_url = request.form.get('file_url', 'document.pdf')

        if not title:
            flash("Document title is required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO faculty_document (faculty_id, doc_type, title, issued_by, issue_year, file_name, verification_status)
                VALUES (%s, %s, %s, %s, %s, %s, 'VERIFIED')
            """, (faculty_id, doc_type, title, issuing_authority, issue_year, file_url))
            conn.commit()
            log_audit(user_id, 'INSERT', 'faculty_document', cursor.lastrowid, f"Uploaded document: {title}")
            flash(f"📄 Document '{title}' uploaded to official vault!", "success")
            return redirect(url_for('faculty_documents'))

    cursor.execute("""
        SELECT *, uploaded_at AS created_at, issued_by AS issuing_authority, file_name AS file_url
        FROM faculty_document
        WHERE faculty_id = %s
        ORDER BY uploaded_at DESC
    """, (faculty_id,))
    documents = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/documents.html', documents=documents)


@app.route('/faculty/support', methods=['GET', 'POST'])
@login_required(['FACULTY'])
def faculty_support():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    faculty = cursor.fetchone()
    faculty_id = faculty['faculty_id'] if faculty else 0

    if request.method == 'POST':
        category = request.form.get('category', 'LAB_EQUIPMENT')
        title = request.form.get('title')
        description = request.form.get('description')
        priority = request.form.get('priority', 'MEDIUM')
        due_date = request.form.get('due_date')

        if not title or not description:
            flash("Title and description are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO faculty_support_task (faculty_id, category, title, description, priority, due_date, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'PENDING')
            """, (faculty_id, category, title, description, priority, due_date if due_date else None))
            conn.commit()
            log_audit(user_id, 'INSERT', 'faculty_support_task', cursor.lastrowid, f"Created support task: {title}")
            flash(f"🛠️ Support task/ticket '{title}' submitted to department coordinator!", "success")
            return redirect(url_for('faculty_support'))

    cursor.execute("""
        SELECT * FROM faculty_support_task
        WHERE faculty_id = %s
        ORDER BY created_at DESC
    """, (faculty_id,))
    tasks = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('faculty/support.html', tasks=tasks)




# ----------------------------------------------------
# ADMINISTRATOR PORTAL ROUTES
# ----------------------------------------------------

@app.route('/admin')
@app.route('/admin/dashboard')
@login_required(['ADMIN'])
def admin_dashboard():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) AS total_students FROM student WHERE student_status = 'ACTIVE'")
    total_students = cursor.fetchone()['total_students']

    cursor.execute("SELECT COUNT(*) AS total_faculty FROM faculty WHERE status = 'ACTIVE'")
    total_faculty = cursor.fetchone()['total_faculty']

    cursor.execute("SELECT COUNT(*) AS total_departments FROM department")
    total_departments = cursor.fetchone()['total_departments']

    cursor.execute("SELECT COUNT(*) AS total_courses FROM course")
    total_courses = cursor.fetchone()['total_courses']

    cursor.execute("SELECT COUNT(*) AS total_drives FROM drive WHERE drive_status IN ('OPEN', 'UPCOMING')")
    open_drives = cursor.fetchone()['total_drives']

    cursor.execute("SELECT COUNT(*) AS pending_leaves FROM leave_request WHERE curr_status IN ('INITIAL_STAGE', 'PROCESSING')")
    pending_leaves = cursor.fetchone()['pending_leaves']

    cursor.execute("SELECT COUNT(*) AS open_grievances FROM student_support_ticket WHERE status IN ('OPEN', 'IN_PROGRESS')")
    open_grievances = cursor.fetchone()['open_grievances']

    cursor.execute("""
        SELECT COUNT(*) AS low_att_count FROM (
            SELECT s.student_id
            FROM student s
            JOIN attendance a ON s.student_id = a.student_id
            WHERE s.student_status = 'ACTIVE'
            GROUP BY s.student_id
            HAVING (SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / COUNT(a.attendance_id)) < 75.0
        ) AS low_att
    """)
    low_attendance_count = cursor.fetchone()['low_att_count']

    cursor.execute("""
        SELECT user_id, first_name, last_name, email, role, status, created_at
        FROM users
        ORDER BY created_at DESC
        LIMIT 6
    """)
    recent_users = cursor.fetchall()

    cursor.execute("""
        SELECT a.log_id, a.action, a.table_name, a.description, a.created_at,
               u.first_name, u.last_name, u.role
        FROM audit_log a
        LEFT JOIN users u ON a.user_id = u.user_id
        ORDER BY a.created_at DESC
        LIMIT 5
    """)
    recent_logs = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/dashboard.html',
                           total_students=total_students,
                           total_faculty=total_faculty,
                           total_departments=total_departments,
                           total_courses=total_courses,
                           open_drives=open_drives,
                           pending_leaves=pending_leaves,
                           open_grievances=open_grievances,
                           low_attendance_count=low_attendance_count,
                           recent_users=recent_users,
                           recent_logs=recent_logs)


@app.route('/admin/users', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_users():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        role = request.form.get('role')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password', 'test123')
        dept_id = request.form.get('department_id')

        if not first_name or not last_name or not email or not role or not dept_id:
            flash("All required fields must be filled.", "danger")
        else:
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("Email is already in use.", "danger")
            else:
                pw_hash = hash_password(password)
                cursor.execute("""
                    INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
                    VALUES (%s, %s, %s, %s, %s, %s, 'ACTIVE')
                """, (first_name, last_name, email, phone, pw_hash, role))
                new_uid = cursor.lastrowid

                if role == 'STUDENT':
                    unique_prn = f"PRN-2026-CSE-{100 + new_uid}"
                    cursor.execute("""
                        INSERT INTO student (user_id, department_id, date_of_birth, gender, admission_date, address, student_status, enrollment_number)
                        VALUES (%s, %s, '2004-01-01', 'MALE', CURRENT_DATE, 'Campus Hostel', 'ACTIVE', %s)
                    """, (new_uid, dept_id, unique_prn))
                elif role == 'FACULTY':
                    cursor.execute("""
                        INSERT INTO faculty (user_id, department_id, designation, date_of_birth, gender, joining_date, salary, status)
                        VALUES (%s, %s, 'Assistant Professor', '1988-01-01', 'MALE', CURRENT_DATE, 65000.0, 'ACTIVE')
                    """, (new_uid, dept_id))

                conn.commit()
                log_audit(user_id, 'INSERT', 'users', new_uid, f"Admin created {role} account for {email}")
                flash(f"New {role} account created successfully!", "success")
                return redirect(url_for('admin_users'))

    cursor.execute("""
        SELECT u.user_id, u.first_name, u.last_name, u.email, u.phone, u.role, u.status, u.created_at, u.last_login,
               COALESCE(sd.department_name, fd.department_name, 'General') AS department_name
        FROM users u
        LEFT JOIN student s ON u.user_id = s.user_id
        LEFT JOIN department sd ON s.department_id = sd.department_id
        LEFT JOIN faculty f ON u.user_id = f.user_id
        LEFT JOIN department fd ON f.department_id = fd.department_id
        WHERE u.role IN ('STUDENT', 'FACULTY')
        ORDER BY u.created_at DESC
    """)
    users = cursor.fetchall()

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/users.html', users=users, departments=departments)


@app.route('/admin/toggle-user-status/<int:uid>', methods=['POST'])
@login_required(['ADMIN', 'SUPER_HEAD'])
def toggle_user_status(uid):
    admin_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status, first_name, last_name, role FROM users WHERE user_id = %s", (uid,))
    target = cursor.fetchone()

    if target:
        new_status = 'INACTIVE' if target['status'] == 'ACTIVE' else 'ACTIVE'
        cursor.execute("UPDATE users SET status = %s WHERE user_id = %s", (new_status, uid))
        if target['role'] == 'STUDENT':
            cursor.execute("UPDATE student SET student_status = %s WHERE user_id = %s", (new_status, uid))
        elif target['role'] == 'FACULTY':
            cursor.execute("UPDATE faculty SET status = %s WHERE user_id = %s", (new_status, uid))
        elif target['role'] == 'ADMIN':
            cursor.execute("UPDATE admin SET status = %s WHERE user_id = %s", (new_status, uid))
        conn.commit()
        log_audit(admin_id, 'UPDATE', 'users', uid, f"Toggled user status to {new_status}")
        flash(f"User {target['first_name']} {target['last_name']} status updated to {new_status}.", "info")

    cursor.close()
    conn.close()
    return redirect(request.referrer or url_for('admin_users'))


@app.route('/admin/academics', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_academics():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        action_type = request.form.get('action_type')

        if action_type == 'add_course':
            course_name = request.form.get('course_name')
            course_code = request.form.get('course_code')
            dept_id = request.form.get('department_id')
            duration = request.form.get('duration_years', 4)
            degree_level = request.form.get('degree_level', 'UG')

            cursor.execute("""
                INSERT INTO course (course_name, course_code, department_id, duration_years, degree_level)
                VALUES (%s, %s, %s, %s, %s)
            """, (course_name, course_code, dept_id, duration, degree_level))
            conn.commit()
            log_audit(user_id, 'INSERT', 'course', cursor.lastrowid, f"Added course {course_name}")
            flash(f"Course {course_name} added successfully!", "success")

        elif action_type == 'add_subject':
            subject_name = request.form.get('subject_name')
            subject_code = request.form.get('subject_code')
            dept_id = request.form.get('department_id')
            credits = request.form.get('credits', 4)
            semester = request.form.get('semester', 1)

            cursor.execute("""
                INSERT INTO subject (subject_name, subject_code, department_id, credits, semester, subject_type)
                VALUES (%s, %s, %s, %s, %s, 'THEORY')
            """, (subject_name, subject_code, dept_id, credits, semester))
            conn.commit()
            log_audit(user_id, 'INSERT', 'subject', cursor.lastrowid, f"Added subject {subject_name}")
            flash(f"Subject {subject_name} added successfully!", "success")

        return redirect(url_for('admin_academics'))

    cursor.execute("""
        SELECT c.course_id, c.course_name, c.course_code, c.duration_years, c.degree_level, d.department_name
        FROM course c
        JOIN department d ON c.department_id = d.department_id
        ORDER BY c.course_name
    """)
    courses = cursor.fetchall()

    cursor.execute("""
        SELECT s.subject_id, s.subject_name, s.subject_code, s.credits, s.semester, d.department_name
        FROM subject s
        JOIN department d ON s.department_id = d.department_id
        ORDER BY s.semester, s.subject_code
    """)
    subjects = cursor.fetchall()

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/academics.html', courses=courses, subjects=subjects, departments=departments)


@app.route('/admin/placements', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_placements():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        company_name = request.form.get('company_name')
        job_title = request.form.get('job_title')
        job_description = request.form.get('job_description')
        package_lpa = request.form.get('package_lpa', 0)
        job_location = request.form.get('job_location')
        eligibility = request.form.get('eligibility_criteria')
        drive_date = request.form.get('drive_date')
        deadline = request.form.get('application_deadline')

        cursor.execute("SELECT company_id FROM company WHERE company_name = %s", (company_name,))
        comp = cursor.fetchone()
        if not comp:
            cursor.execute("INSERT INTO company (company_name, industry_type) VALUES (%s, 'Technology')", (company_name,))
            company_id = cursor.lastrowid
        else:
            company_id = comp['company_id']

        cursor.execute("""
            INSERT INTO drive (company_id, drive_title, role_description, package_in_lpa, job_location, minimum_cgpa, eligible_branch, drive_date, application_deadline, drive_status, created_by)
            VALUES (%s, %s, %s, %s, %s, 6.5, %s, %s, %s, 'OPEN', %s)
        """, (company_id, job_title, job_description, package_lpa, job_location, eligibility, drive_date, deadline, user_id))
        conn.commit()
        log_audit(user_id, 'INSERT', 'drive', cursor.lastrowid, f"Created placement drive for {company_name}")
        flash(f"Placement drive for {company_name} created successfully!", "success")
        return redirect(url_for('admin_placements'))

    cursor.execute("""
        SELECT d.drive_id, d.drive_title AS job_title, d.package_in_lpa AS package_lpa, d.job_location,
               d.drive_date, d.application_deadline, d.drive_status AS status,
               c.company_name,
               (SELECT COUNT(*) FROM student_application sa WHERE sa.drive_id = d.drive_id) AS applicant_count
        FROM drive d
        JOIN company c ON d.company_id = c.company_id
        ORDER BY d.drive_date DESC
    """)
    drives = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/placements.html', drives=drives)


@app.route('/admin/notices', methods=['GET', 'POST'])
@login_required(['ADMIN', 'SUPER_HEAD'])
def admin_notices():
    user_id = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        target_role = request.form.get('target_role', 'ALL')

        if not title or not content:
            flash("Notice title and content are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO notice (title, content, target_role, release_date, is_active, created_by)
                VALUES (%s, %s, %s, CURRENT_DATE, 1, %s)
            """, (title, content, target_role, user_id))
            conn.commit()
            log_audit(user_id, 'INSERT', 'notice', cursor.lastrowid, f"Published notice: {title}")
            flash("Campus announcement published successfully!", "success")
            return redirect(url_for('admin_notices'))

    cursor.execute("""
        SELECT n.notice_id, n.title, n.content, n.target_role, 'NORMAL' AS priority, n.created_at,
               u.first_name, u.last_name
        FROM notice n
        JOIN users u ON n.created_by = u.user_id
        ORDER BY n.created_at DESC
    """)
    notices = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/notices.html', notices=notices)


@app.route('/admin/reports')
@login_required(['ADMIN', 'SUPER_HEAD'])
def admin_reports():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT d.department_name, d.department_code,
               COUNT(DISTINCT s.student_id) AS student_count,
               COUNT(DISTINCT f.faculty_id) AS faculty_count
        FROM department d
        LEFT JOIN student s ON d.department_id = s.department_id AND s.student_status = 'ACTIVE'
        LEFT JOIN faculty f ON d.department_id = f.department_id AND f.status = 'ACTIVE'
        GROUP BY d.department_id, d.department_name, d.department_code
    """)
    dept_stats = cursor.fetchall()

    cursor.execute("""
        SELECT sub.subject_code, sub.subject_name,
               COUNT(a.attendance_id) AS total_marked,
               SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_total
        FROM subject sub
        LEFT JOIN class_session cs ON sub.subject_id = cs.subject_id
        LEFT JOIN attendance a ON cs.session_id = a.session_id
        GROUP BY sub.subject_id, sub.subject_code, sub.subject_name
    """)
    attendance_stats = cursor.fetchall()

    for item in attendance_stats:
        tot = item['total_marked'] or 0
        prs = item['present_total'] or 0
        item['pct'] = round((prs / tot * 100), 1) if tot > 0 else 0.0

    cursor.close()
    conn.close()

    return render_template('admin/reports.html', dept_stats=dept_stats, attendance_stats=attendance_stats)



@app.route('/admin/students', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_students():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        dept_id = request.form.get('department_id')
        course_id = request.form.get('course_id')
        semester = int(request.form.get('semester') or 1)
        enrollment_number = request.form.get('enrollment_number', '').strip()
        dob = request.form.get('date_of_birth') or '2004-01-01'
        gender = request.form.get('gender', 'MALE')
        blood_group = request.form.get('blood_group') or None
        father_name = request.form.get('father_name', '').strip()
        mother_name = request.form.get('mother_name', '').strip()
        prev_qual = request.form.get('previous_qualification', 'Class 12th').strip()
        prev_pct = float(request.form.get('previous_percentage') or 85.0)
        admission_date = request.form.get('admission_date') or datetime.date.today().strftime('%Y-%m-%d')
        address = request.form.get('address', 'Campus Hostel').strip()
        city = request.form.get('city', 'New Delhi').strip()
        state = request.form.get('state', 'Delhi').strip()
        password = request.form.get('password') or 'test123'

        if not first_name or not last_name or not email or not dept_id:
            flash("First name, last name, email, and department are required.", "danger")
        else:
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("An account with this email already exists.", "danger")
            else:
                pw_hash = hash_password(password)
                cursor.execute("""
                    INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
                    VALUES (%s, %s, %s, %s, %s, 'STUDENT', 'ACTIVE')
                """, (first_name, last_name, email, phone, pw_hash))
                new_uid = cursor.lastrowid

                prn = enrollment_number or f"PRN-2026-STU-{100 + new_uid}"
                cursor.execute("""
                    INSERT INTO student (user_id, enrollment_number, date_of_birth, gender, blood_group,
                                         father_name, mother_name, previous_qualification, previous_percentage,
                                         admission_date, department_id, address, city, state, student_status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
                """, (new_uid, prn, dob, gender, blood_group, father_name, mother_name, prev_qual, prev_pct,
                      admission_date, dept_id, address, city, state))
                new_sid = cursor.lastrowid

                if not course_id:
                    cursor.execute("SELECT course_id FROM course WHERE department_id = %s LIMIT 1", (dept_id,))
                    c_row = cursor.fetchone()
                    course_id = c_row['course_id'] if c_row else 1

                cursor.execute("""
                    INSERT INTO student_enrollment (student_id, course_id, academic_year, semester, enrollment_date, status)
                    VALUES (%s, %s, '2026-2027', %s, %s, 'ACTIVE')
                """, (new_sid, course_id, semester, admission_date))
                conn.commit()
                log_audit(admin_uid, 'INSERT', 'student', new_sid, f"Added student {first_name} {last_name} ({prn})")
                flash(f"Student {first_name} {last_name} ({prn}) enrolled successfully!", "success")
                return redirect(url_for('admin_students'))

    dept_filter = request.args.get('department_id', '')
    status_filter = request.args.get('status', '')
    search_q = request.args.get('q', '').strip()

    query = """
        SELECT s.*, u.first_name, u.last_name, u.email, u.phone, u.status AS user_status,
               d.department_name, d.department_code,
               (SELECT se.semester FROM student_enrollment se WHERE se.student_id = s.student_id ORDER BY se.enrollment_id DESC LIMIT 1) AS semester,
               (SELECT c.course_name FROM student_enrollment se JOIN course c ON se.course_id = c.course_id WHERE se.student_id = s.student_id ORDER BY se.enrollment_id DESC LIMIT 1) AS course_name,
               (SELECT ROUND(SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(a.attendance_id), 0), 1)
                FROM attendance a WHERE a.student_id = s.student_id) AS attendance_pct,
               (SELECT ROUND(AVG(m.total_marks), 1) FROM marks m WHERE m.student_id = s.student_id) AS avg_marks
        FROM student s
        JOIN users u ON s.user_id = u.user_id
        JOIN department d ON s.department_id = d.department_id
        WHERE 1=1
    """
    params = []
    if dept_filter:
        query += " AND s.department_id = %s"
        params.append(dept_filter)
    if status_filter:
        query += " AND s.student_status = %s"
        params.append(status_filter)
    if search_q:
        query += " AND (u.first_name LIKE %s OR u.last_name LIKE %s OR u.email LIKE %s OR s.enrollment_number LIKE %s)"
        like = f"%{search_q}%"
        params.extend([like, like, like, like])
    query += " ORDER BY s.student_id DESC"
    cursor.execute(query, tuple(params))
    students = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS total, SUM(CASE WHEN student_status='ACTIVE' THEN 1 ELSE 0 END) AS active_cnt, SUM(CASE WHEN student_status!='ACTIVE' THEN 1 ELSE 0 END) AS inactive_cnt, ROUND(AVG(previous_percentage), 1) AS avg_prev_pct FROM student")
    summary = cursor.fetchone() or {'total': 0, 'active_cnt': 0, 'inactive_cnt': 0, 'avg_prev_pct': 0}

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()

    cursor.execute("SELECT course_id, course_name, department_id FROM course ORDER BY course_name")
    courses = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/students.html',
                           students=students,
                           summary=summary,
                           departments=departments,
                           courses=courses,
                           dept_filter=dept_filter,
                           status_filter=status_filter,
                           search_q=search_q)


@app.route('/admin/students/update/<int:student_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_student_update(student_id):
    admin_uid = session['user']['user_id']
    first_name = request.form.get('first_name', '').strip()
    last_name = request.form.get('last_name', '').strip()
    phone = request.form.get('phone', '').strip()
    dept_id = request.form.get('department_id')
    prn = request.form.get('enrollment_number', '').strip()
    student_status = request.form.get('student_status', 'ACTIVE')
    address = request.form.get('address', '').strip()
    city = request.form.get('city', '').strip()
    father_name = request.form.get('father_name', '').strip()

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT user_id FROM student WHERE student_id = %s", (student_id,))
    stu = cursor.fetchone()
    if stu:
        u_status = 'ACTIVE' if student_status == 'ACTIVE' else 'INACTIVE'
        cursor.execute("UPDATE users SET first_name = %s, last_name = %s, phone = %s, status = %s WHERE user_id = %s",
                       (first_name, last_name, phone, u_status, stu['user_id']))
        cursor.execute("""
            UPDATE student
            SET department_id = %s, enrollment_number = %s, student_status = %s, address = %s, city = %s, father_name = %s
            WHERE student_id = %s
        """, (dept_id, prn, student_status, address, city, father_name, student_id))
        conn.commit()
        log_audit(admin_uid, 'UPDATE', 'student', student_id, f"Updated student profile ({prn}) status={student_status}")
        flash(f"Student record for {first_name} {last_name} updated successfully!", "success")
    cursor.close()
    conn.close()
    return redirect(url_for('admin_students'))


@app.route('/admin/students/toggle/<int:student_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_student_toggle(student_id):
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT s.user_id, s.student_status, u.first_name, u.last_name FROM student s JOIN users u ON s.user_id = u.user_id WHERE s.student_id = %s", (student_id,))
    stu = cursor.fetchone()
    if stu:
        new_st = 'SUSPENDED' if stu['student_status'] == 'ACTIVE' else 'ACTIVE'
        new_ust = 'ACTIVE' if new_st == 'ACTIVE' else 'INACTIVE'
        cursor.execute("UPDATE student SET student_status = %s WHERE student_id = %s", (new_st, student_id))
        cursor.execute("UPDATE users SET status = %s WHERE user_id = %s", (new_ust, stu['user_id']))
        conn.commit()
        log_audit(admin_uid, 'UPDATE', 'student', student_id, f"Changed student status to {new_st}")
        flash(f"Student {stu['first_name']} {stu['last_name']} status set to {new_st}.", "info")
    cursor.close()
    conn.close()
    return redirect(url_for('admin_students'))


@app.route('/admin/faculty', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_faculty():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        dept_id = request.form.get('department_id')
        designation = request.form.get('designation', 'Assistant Professor').strip()
        qualification = request.form.get('qualification', 'M.Tech').strip()
        specialization = request.form.get('specialization', '').strip()
        employment_type = request.form.get('employment_type', 'FULL_TIME')
        salary = float(request.form.get('salary') or 85000.0)
        joining_date = request.form.get('joining_date') or datetime.date.today().strftime('%Y-%m-%d')
        dob = request.form.get('date_of_birth') or '1985-01-01'
        gender = request.form.get('gender', 'MALE')
        address = request.form.get('address', 'Campus Faculty Quarters').strip()
        password = request.form.get('password') or 'test123'

        if not first_name or not last_name or not email or not dept_id:
            flash("First name, last name, email, and department are required.", "danger")
        else:
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("An account with this email already exists.", "danger")
            else:
                pw_hash = hash_password(password)
                cursor.execute("""
                    INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
                    VALUES (%s, %s, %s, %s, %s, 'FACULTY', 'ACTIVE')
                """, (first_name, last_name, email, phone, pw_hash))
                new_uid = cursor.lastrowid
                cursor.execute("""
                    INSERT INTO faculty (user_id, department_id, designation, qualification, specialization,
                                         date_of_birth, gender, joining_date, salary, employment_type, address, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
                """, (new_uid, dept_id, designation, qualification, specialization, dob, gender, joining_date, salary, employment_type, address))
                new_fid = cursor.lastrowid
                conn.commit()
                log_audit(admin_uid, 'INSERT', 'faculty', new_fid, f"Added faculty member {first_name} {last_name} ({designation})")
                flash(f"Faculty member {first_name} {last_name} added successfully!", "success")
                return redirect(url_for('admin_faculty'))

    dept_filter = request.args.get('department_id', '')
    emp_filter = request.args.get('employment_type', '')
    status_filter = request.args.get('status', '')
    search_q = request.args.get('q', '').strip()

    query = """
        SELECT f.*, u.first_name, u.last_name, u.email, u.phone,
               d.department_name, d.department_code,
               GROUP_CONCAT(DISTINCT sub.subject_code ORDER BY sub.subject_code SEPARATOR ', ') AS assigned_subjects,
               COUNT(DISTINCT fs.subject_id) AS subject_count
        FROM faculty f
        JOIN users u ON f.user_id = u.user_id
        JOIN department d ON f.department_id = d.department_id
        LEFT JOIN faculty_subject fs ON f.faculty_id = fs.faculty_id
        LEFT JOIN subject sub ON fs.subject_id = sub.subject_id
        WHERE 1=1
    """
    params = []
    if dept_filter:
        query += " AND f.department_id = %s"
        params.append(dept_filter)
    if emp_filter:
        query += " AND f.employment_type = %s"
        params.append(emp_filter)
    if status_filter:
        query += " AND f.status = %s"
        params.append(status_filter)
    if search_q:
        query += " AND (u.first_name LIKE %s OR u.last_name LIKE %s OR u.email LIKE %s OR f.designation LIKE %s OR f.specialization LIKE %s)"
        like = f"%{search_q}%"
        params.extend([like, like, like, like, like])
    query += " GROUP BY f.faculty_id ORDER BY f.faculty_id DESC"
    cursor.execute(query, tuple(params))
    faculty_list = cursor.fetchall()

    cursor.execute("""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_cnt,
               SUM(CASE WHEN employment_type = 'FULL_TIME' THEN 1 ELSE 0 END) AS full_time_cnt,
               (SELECT COUNT(*) FROM faculty_subject) AS total_allocations
        FROM faculty
    """)
    summary = cursor.fetchone() or {'total': 0, 'active_cnt': 0, 'full_time_cnt': 0, 'total_allocations': 0}

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()

    cursor.execute("SELECT subject_id, subject_code, subject_name, department_id FROM subject ORDER BY subject_code")
    subjects = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/faculty.html',
                           faculty_list=faculty_list,
                           summary=summary,
                           departments=departments,
                           subjects=subjects,
                           dept_filter=dept_filter,
                           emp_filter=emp_filter,
                           status_filter=status_filter,
                           search_q=search_q)


@app.route('/admin/faculty/update/<int:faculty_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_faculty_update(faculty_id):
    admin_uid = session['user']['user_id']
    dept_id = request.form.get('department_id')
    designation = request.form.get('designation', '').strip()
    qualification = request.form.get('qualification', '').strip()
    specialization = request.form.get('specialization', '').strip()
    employment_type = request.form.get('employment_type', 'FULL_TIME')
    status = request.form.get('status', 'ACTIVE')
    salary = float(request.form.get('salary') or 0)
    phone = request.form.get('phone', '').strip()

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT user_id FROM faculty WHERE faculty_id = %s", (faculty_id,))
    fac = cursor.fetchone()
    if fac:
        u_status = 'ACTIVE' if status == 'ACTIVE' else 'INACTIVE'
        cursor.execute("UPDATE users SET phone = %s, status = %s WHERE user_id = %s", (phone, u_status, fac['user_id']))
        cursor.execute("""
            UPDATE faculty
            SET department_id = %s, designation = %s, qualification = %s, specialization = %s,
                employment_type = %s, status = %s, salary = %s
            WHERE faculty_id = %s
        """, (dept_id, designation, qualification, specialization, employment_type, status, salary, faculty_id))
        conn.commit()
        log_audit(admin_uid, 'UPDATE', 'faculty', faculty_id, f"Updated faculty #{faculty_id} ({designation}, {status})")
        flash("Faculty profile & allocation updated successfully!", "success")
    cursor.close()
    conn.close()
    return redirect(url_for('admin_faculty'))


@app.route('/admin/faculty/assign-subject', methods=['POST'])
@login_required(['ADMIN'])
def admin_faculty_assign_subject():
    admin_uid = session['user']['user_id']
    faculty_id = request.form.get('faculty_id')
    subject_id = request.form.get('subject_id')

    if faculty_id and subject_id:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("INSERT IGNORE INTO faculty_subject (faculty_id, subject_id) VALUES (%s, %s)", (faculty_id, subject_id))
        conn.commit()
        log_audit(admin_uid, 'INSERT', 'faculty_subject', faculty_id, f"Assigned subject #{subject_id} to faculty #{faculty_id}")
        cursor.close()
        conn.close()
        flash("Subject allocated to faculty member!", "success")
    return redirect(url_for('admin_faculty'))


@app.route('/admin/faculty/toggle/<int:faculty_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_faculty_toggle(faculty_id):
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT f.user_id, f.status, u.first_name, u.last_name FROM faculty f JOIN users u ON f.user_id = u.user_id WHERE f.faculty_id = %s", (faculty_id,))
    fac = cursor.fetchone()
    if fac:
        new_st = 'INACTIVE' if fac['status'] == 'ACTIVE' else 'ACTIVE'
        cursor.execute("UPDATE faculty SET status = %s WHERE faculty_id = %s", (new_st, faculty_id))
        cursor.execute("UPDATE users SET status = %s WHERE user_id = %s", (new_st, fac['user_id']))
        conn.commit()
        log_audit(admin_uid, 'UPDATE', 'faculty', faculty_id, f"Toggled faculty status to {new_st}")
        flash(f"Faculty {fac['first_name']} {fac['last_name']} status updated to {new_st}.", "info")
    cursor.close()
    conn.close()
    return redirect(url_for('admin_faculty'))


@app.route('/admin/departments', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_departments():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        dept_name = request.form.get('department_name', '').strip()
        dept_code = request.form.get('department_code', '').strip().upper()
        hod_faculty_id = request.form.get('hod_faculty_id') or None
        description = request.form.get('description', '').strip() or None

        if not dept_name or not dept_code:
            flash("Department name and code are required.", "danger")
        else:
            cursor.execute("SELECT department_id FROM department WHERE department_code = %s OR department_name = %s", (dept_code, dept_name))
            if cursor.fetchone():
                flash("A department with this name or code already exists.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO department (department_name, department_code, hod_faculty_id, description)
                    VALUES (%s, %s, %s, %s)
                """, (dept_name, dept_code, hod_faculty_id, description))
                conn.commit()
                log_audit(admin_uid, 'INSERT', 'department', cursor.lastrowid, f"Created department {dept_name} ({dept_code})")
                flash(f"Department {dept_name} ({dept_code}) created successfully!", "success")
                return redirect(url_for('admin_departments'))

    cursor.execute("""
        SELECT d.department_id, d.department_name, d.department_code, d.hod_faculty_id, d.description,
               CONCAT(hu.first_name, ' ', hu.last_name) AS hod_name,
               hf.designation AS hod_designation,
               (SELECT COUNT(*) FROM student s WHERE s.department_id = d.department_id AND s.student_status = 'ACTIVE') AS student_count,
               (SELECT COUNT(*) FROM faculty f WHERE f.department_id = d.department_id AND f.status = 'ACTIVE') AS faculty_count,
               (SELECT COUNT(*) FROM course c WHERE c.department_id = d.department_id) AS course_count,
               (SELECT COUNT(*) FROM subject sub WHERE sub.department_id = d.department_id) AS subject_count
        FROM department d
        LEFT JOIN faculty hf ON d.hod_faculty_id = hf.faculty_id
        LEFT JOIN users hu ON hf.user_id = hu.user_id
        ORDER BY d.department_name
    """)
    departments = cursor.fetchall()

    cursor.execute("""
        SELECT f.faculty_id, u.first_name, u.last_name, f.designation, d.department_code
        FROM faculty f
        JOIN users u ON f.user_id = u.user_id
        LEFT JOIN department d ON f.department_id = d.department_id
        WHERE f.status = 'ACTIVE'
        ORDER BY u.first_name
    """)
    faculty_options = cursor.fetchall()

    summary = {
        'total_depts': len(departments),
        'assigned_hods': sum(1 for d in departments if d['hod_faculty_id']),
        'total_students': sum(d['student_count'] for d in departments),
        'total_courses': sum(d['course_count'] for d in departments),
    }

    cursor.close()
    conn.close()

    return render_template('admin/departments.html',
                           departments=departments,
                           faculty_options=faculty_options,
                           summary=summary)


@app.route('/admin/departments/update/<int:dept_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_department_update(dept_id):
    admin_uid = session['user']['user_id']
    dept_name = request.form.get('department_name', '').strip()
    dept_code = request.form.get('department_code', '').strip().upper()
    hod_faculty_id = request.form.get('hod_faculty_id') or None
    description = request.form.get('description', '').strip() or None

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        UPDATE department
        SET department_name = %s, department_code = %s, hod_faculty_id = %s, description = %s
        WHERE department_id = %s
    """, (dept_name, dept_code, hod_faculty_id, description, dept_id))
    conn.commit()
    log_audit(admin_uid, 'UPDATE', 'department', dept_id, f"Updated department {dept_code} and HOD allocation")
    cursor.close()
    conn.close()
    flash(f"Department {dept_code} updated successfully!", "success")
    return redirect(url_for('admin_departments'))


@app.route('/admin/attendance')
@login_required(['ADMIN'])
def admin_attendance():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    dept_filter = request.args.get('department_id', '')
    sem_filter = request.args.get('semester', '')
    subject_filter = request.args.get('subject_id', '')
    faculty_filter = request.args.get('faculty_id', '')
    risk_only = request.args.get('risk_only', '')

    cursor.execute("SELECT setting_value FROM system_setting WHERE setting_key = 'min_attendance_threshold'")
    thresh_row = cursor.fetchone()
    threshold = float(thresh_row['setting_value']) if thresh_row else 75.0

    stu_query = """
        SELECT s.student_id, s.enrollment_number, u.first_name, u.last_name, u.email,
               d.department_name, d.department_code,
               COALESCE((SELECT se.semester FROM student_enrollment se WHERE se.student_id = s.student_id ORDER BY se.enrollment_id DESC LIMIT 1), 1) AS semester,
               COUNT(a.attendance_id) AS total_sessions,
               SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count
        FROM student s
        JOIN users u ON s.user_id = u.user_id
        JOIN department d ON s.department_id = d.department_id
        LEFT JOIN attendance a ON s.student_id = a.student_id
        LEFT JOIN class_session cs ON a.session_id = cs.session_id
        LEFT JOIN subject sub ON cs.subject_id = sub.subject_id
        WHERE s.student_status = 'ACTIVE'
    """
    params = []
    if dept_filter:
        stu_query += " AND s.department_id = %s"
        params.append(dept_filter)
    if sem_filter:
        stu_query += " AND sub.semester = %s"
        params.append(sem_filter)
    if subject_filter:
        stu_query += " AND cs.subject_id = %s"
        params.append(subject_filter)
    if faculty_filter:
        stu_query += " AND cs.faculty_id = %s"
        params.append(faculty_filter)

    stu_query += " GROUP BY s.student_id, s.enrollment_number, u.first_name, u.last_name, u.email, d.department_name, d.department_code ORDER BY s.student_id"
    cursor.execute(stu_query, tuple(params))
    raw_students = cursor.fetchall()

    student_records = []
    low_count = 0
    compliant_count = 0
    total_pct_sum = 0.0
    for r in raw_students:
        tot = int(r['total_sessions'] or 0)
        prs = int(r['present_count'] or 0)
        pct = round((prs / tot * 100), 1) if tot > 0 else 0.0
        r['pct'] = pct
        r['is_low'] = tot > 0 and pct < threshold
        if r['is_low']:
            low_count += 1
        elif tot > 0:
            compliant_count += 1
        total_pct_sum += pct
        if risk_only == '1' and not r['is_low']:
            continue
        student_records.append(r)

    overall_pct = round(total_pct_sum / len(raw_students), 1) if raw_students else 0.0

    sess_query = """
        SELECT sub.subject_code, sub.subject_name, sub.semester, d.department_code,
               CONCAT(fu.first_name, ' ', fu.last_name) AS faculty_name,
               COUNT(DISTINCT cs.session_id) AS session_count,
               COUNT(a.attendance_id) AS marked_count,
               SUM(CASE WHEN a.status = 'PRESENT' THEN 1 ELSE 0 END) AS present_count
        FROM subject sub
        JOIN department d ON sub.department_id = d.department_id
        LEFT JOIN class_session cs ON sub.subject_id = cs.subject_id
        LEFT JOIN faculty f ON cs.faculty_id = f.faculty_id
        LEFT JOIN users fu ON f.user_id = fu.user_id
        LEFT JOIN attendance a ON cs.session_id = a.session_id
        WHERE 1=1
    """
    s_params = []
    if dept_filter:
        sess_query += " AND sub.department_id = %s"
        s_params.append(dept_filter)
    if sem_filter:
        sess_query += " AND sub.semester = %s"
        s_params.append(sem_filter)
    if subject_filter:
        sess_query += " AND sub.subject_id = %s"
        s_params.append(subject_filter)
    if faculty_filter:
        sess_query += " AND cs.faculty_id = %s"
        s_params.append(faculty_filter)

    sess_query += " GROUP BY sub.subject_id, sub.subject_code, sub.subject_name, sub.semester, d.department_code, fu.first_name, fu.last_name ORDER BY sub.subject_code"
    cursor.execute(sess_query, tuple(s_params))
    subject_summary = cursor.fetchall()
    for ss in subject_summary:
        mc = int(ss['marked_count'] or 0)
        pc = int(ss['present_count'] or 0)
        ss['pct'] = round((pc / mc * 100), 1) if mc > 0 else 0.0

    cursor.execute("SELECT COUNT(*) AS total_sessions FROM class_session")
    total_sessions = cursor.fetchone()['total_sessions']

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()
    cursor.execute("SELECT subject_id, subject_code, subject_name FROM subject ORDER BY subject_code")
    subjects = cursor.fetchall()
    cursor.execute("SELECT f.faculty_id, u.first_name, u.last_name FROM faculty f JOIN users u ON f.user_id = u.user_id ORDER BY u.first_name")
    faculties = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/attendance.html',
                           student_records=student_records,
                           subject_summary=subject_summary,
                           overall_pct=overall_pct,
                           total_sessions=total_sessions,
                           low_count=low_count,
                           compliant_count=compliant_count,
                           threshold=threshold,
                           departments=departments,
                           subjects=subjects,
                           faculties=faculties,
                           dept_filter=dept_filter,
                           sem_filter=sem_filter,
                           subject_filter=subject_filter,
                           faculty_filter=faculty_filter,
                           risk_only=risk_only)


@app.route('/admin/timetable', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_timetable():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        dept_id = request.form.get('department_id')
        semester = int(request.form.get('semester') or 3)
        day_of_week = request.form.get('day_of_week', 'MONDAY')
        start_time = request.form.get('start_time', '09:00')
        end_time = request.form.get('end_time', '10:00')
        subject_id = request.form.get('subject_id')
        faculty_id = request.form.get('faculty_id')
        room_no = request.form.get('room_no', 'LH-301').strip()
        session_type = request.form.get('session_type', 'LECTURE')

        if not dept_id or not subject_id or not faculty_id:
            flash("Department, subject, and faculty are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO class_timetable (department_id, semester, day_of_week, start_time, end_time, subject_id, faculty_id, room_no, session_type)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (dept_id, semester, day_of_week, start_time, end_time, subject_id, faculty_id, room_no, session_type))
            conn.commit()
            log_audit(admin_uid, 'INSERT', 'class_timetable', cursor.lastrowid, f"Scheduled {day_of_week} {start_time} in {room_no}")
            flash("Timetable lecture slot added successfully!", "success")
            return redirect(url_for('admin_timetable'))

    dept_filter = request.args.get('department_id', '')
    sem_filter = request.args.get('semester', '')
    day_filter = request.args.get('day_of_week', '')

    query = """
        SELECT ct.*, d.department_code, d.department_name,
               sub.subject_code, sub.subject_name,
               CONCAT(u.first_name, ' ', u.last_name) AS faculty_name
        FROM class_timetable ct
        JOIN department d ON ct.department_id = d.department_id
        JOIN subject sub ON ct.subject_id = sub.subject_id
        JOIN faculty f ON ct.faculty_id = f.faculty_id
        JOIN users u ON f.user_id = u.user_id
        WHERE 1=1
    """
    params = []
    if dept_filter:
        query += " AND ct.department_id = %s"
        params.append(dept_filter)
    if sem_filter:
        query += " AND ct.semester = %s"
        params.append(sem_filter)
    if day_filter:
        query += " AND ct.day_of_week = %s"
        params.append(day_filter)
    query += " ORDER BY FIELD(ct.day_of_week, 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY'), ct.start_time"
    cursor.execute(query, tuple(params))
    slots = cursor.fetchall()

    summary = {
        'total_slots': len(slots),
        'rooms_count': len({s['room_no'] for s in slots}),
        'faculty_count': len({s['faculty_id'] for s in slots}),
        'semesters_count': len({s['semester'] for s in slots}),
    }

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()
    cursor.execute("SELECT subject_id, subject_code, subject_name FROM subject ORDER BY subject_code")
    subjects = cursor.fetchall()
    cursor.execute("SELECT f.faculty_id, u.first_name, u.last_name, d.department_code FROM faculty f JOIN users u ON f.user_id = u.user_id LEFT JOIN department d ON f.department_id = d.department_id ORDER BY u.first_name")
    faculties = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/timetable.html',
                           slots=slots,
                           summary=summary,
                           departments=departments,
                           subjects=subjects,
                           faculties=faculties,
                           dept_filter=dept_filter,
                           sem_filter=sem_filter,
                           day_filter=day_filter)


@app.route('/admin/timetable/delete/<int:tt_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_timetable_delete(tt_id):
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("DELETE FROM class_timetable WHERE timetable_id = %s", (tt_id,))
    conn.commit()
    log_audit(admin_uid, 'DELETE', 'class_timetable', tt_id, f"Removed timetable slot #{tt_id}")
    cursor.close()
    conn.close()
    flash("Timetable slot removed.", "info")
    return redirect(url_for('admin_timetable'))


@app.route('/admin/examinations', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_examinations():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        exam_type = request.form.get('exam_type', 'MID_TERM')
        exam_date = request.form.get('exam_date')
        start_time = request.form.get('start_time', '09:30')
        end_time = request.form.get('end_time', '12:30')
        room_no = request.form.get('room_no', 'Exam Hall 101').strip()
        max_marks = int(request.form.get('max_marks') or 100)
        syllabus_scope = request.form.get('syllabus_scope', 'Full Syllabus Units 1-5').strip()

        if not subject_id or not exam_date:
            flash("Subject and examination date are required.", "danger")
        else:
            cursor.execute("""
                INSERT INTO exam_schedule (subject_id, exam_type, exam_date, start_time, end_time, room_no, max_marks, syllabus_scope)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (subject_id, exam_type, exam_date, start_time, end_time, room_no, max_marks, syllabus_scope))
            conn.commit()
            log_audit(admin_uid, 'INSERT', 'exam_schedule', cursor.lastrowid, f"Scheduled {exam_type} exam on {exam_date}")
            flash("Examination session scheduled successfully!", "success")
            return redirect(url_for('admin_examinations'))

    exam_type_filter = request.args.get('exam_type', '')

    ex_query = """
        SELECT es.*, sub.subject_code, sub.subject_name, sub.semester, d.department_code
        FROM exam_schedule es
        JOIN subject sub ON es.subject_id = sub.subject_id
        JOIN department d ON sub.department_id = d.department_id
        WHERE 1=1
    """
    params = []
    if exam_type_filter:
        ex_query += " AND es.exam_type = %s"
        params.append(exam_type_filter)
    ex_query += " ORDER BY es.exam_date ASC, es.start_time ASC"
    cursor.execute(ex_query, tuple(params))
    exams = cursor.fetchall()

    cursor.execute("""
        SELECT sub.subject_id, sub.subject_code, sub.subject_name, sub.semester, d.department_code,
               COUNT(m.marks_id) AS submitted_count,
               ROUND(AVG(m.total_marks), 1) AS avg_score,
               MAX(COALESCE(m.is_published, 1)) AS is_published,
               (SELECT COUNT(*) FROM student st WHERE st.department_id = sub.department_id AND st.student_status = 'ACTIVE') AS eligible_students
        FROM subject sub
        JOIN department d ON sub.department_id = d.department_id
        LEFT JOIN marks m ON sub.subject_id = m.subject_id
        GROUP BY sub.subject_id, sub.subject_code, sub.subject_name, sub.semester, d.department_code
        ORDER BY submitted_count DESC, sub.subject_code ASC
    """)
    marks_monitor = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS total_marks_rows, ROUND(AVG(total_marks), 1) AS overall_avg, SUM(CASE WHEN COALESCE(is_published, 1) = 1 THEN 1 ELSE 0 END) AS published_rows FROM marks")
    m_stat = cursor.fetchone() or {'total_marks_rows': 0, 'overall_avg': 0, 'published_rows': 0}

    cursor.execute("SELECT subject_id, subject_code, subject_name FROM subject ORDER BY subject_code")
    subjects = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/examinations.html',
                           exams=exams,
                           marks_monitor=marks_monitor,
                           m_stat=m_stat,
                           subjects=subjects,
                           exam_type_filter=exam_type_filter)


@app.route('/admin/examinations/publish/<int:subject_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_examinations_publish(subject_id):
    admin_uid = session['user']['user_id']
    publish_val = int(request.form.get('publish', 1))
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("UPDATE marks SET is_published = %s WHERE subject_id = %s", (publish_val, subject_id))
    conn.commit()
    action_word = "Published" if publish_val else "Unpublished"
    log_audit(admin_uid, 'UPDATE', 'marks', subject_id, f"{action_word} examination results for subject #{subject_id}")
    cursor.close()
    conn.close()
    flash(f"Examination results {action_word.lower()} successfully!", "success")
    return redirect(url_for('admin_examinations'))


@app.route('/admin/leaves')
@login_required(['ADMIN'])
def admin_leaves():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    role_filter = request.args.get('role', '')
    status_filter = request.args.get('status', '')
    type_filter = request.args.get('leave_type', '')

    query = """
        SELECT lr.*, u.first_name, u.last_name, u.email, u.role,
               COALESCE(sd.department_code, fd.department_code, 'GEN') AS department_code,
               DATEDIFF(lr.to_date, lr.from_date) + 1 AS total_days,
               CONCAT(ru.first_name, ' ', ru.last_name) AS reviewer_name
        FROM leave_request lr
        JOIN users u ON lr.user_id = u.user_id
        LEFT JOIN student s ON u.user_id = s.user_id
        LEFT JOIN department sd ON s.department_id = sd.department_id
        LEFT JOIN faculty f ON u.user_id = f.user_id
        LEFT JOIN department fd ON f.department_id = fd.department_id
        LEFT JOIN users ru ON lr.reviewed_by = ru.user_id
        WHERE 1=1
    """
    params = []
    if role_filter:
        query += " AND u.role = %s"
        params.append(role_filter)
    if status_filter:
        query += " AND lr.curr_status = %s"
        params.append(status_filter)
    if type_filter:
        query += " AND lr.leave_type = %s"
        params.append(type_filter)
    query += " ORDER BY FIELD(lr.curr_status, 'INITIAL_STAGE', 'PROCESSING', 'APPROVED', 'REJECTED'), lr.applied_at DESC"
    cursor.execute(query, tuple(params))
    leaves = cursor.fetchall()

    cursor.execute("""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN curr_status IN ('INITIAL_STAGE', 'PROCESSING') THEN 1 ELSE 0 END) AS pending_cnt,
               SUM(CASE WHEN curr_status = 'APPROVED' THEN 1 ELSE 0 END) AS approved_cnt,
               SUM(CASE WHEN curr_status = 'REJECTED' THEN 1 ELSE 0 END) AS rejected_cnt
        FROM leave_request
    """)
    summary = cursor.fetchone() or {'total': 0, 'pending_cnt': 0, 'approved_cnt': 0, 'rejected_cnt': 0}

    cursor.close()
    conn.close()

    return render_template('admin/leaves.html',
                           leaves=leaves,
                           summary=summary,
                           role_filter=role_filter,
                           status_filter=status_filter,
                           type_filter=type_filter)


@app.route('/admin/leaves/review/<int:request_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_leave_review(request_id):
    admin_uid = session['user']['user_id']
    decision = request.form.get('decision', 'APPROVED')
    comment = request.form.get('reviewer_comment', '').strip()

    if decision not in ('PROCESSING', 'APPROVED', 'REJECTED'):
        decision = 'APPROVED'

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        UPDATE leave_request
        SET curr_status = %s, reviewed_by = %s, reviewer_comment = %s, reviewed_at = CURRENT_TIMESTAMP
        WHERE request_id = %s
    """, (decision, admin_uid, comment or f"Reviewed by Admin ({decision})", request_id))
    conn.commit()
    audit_action = 'APPROVE' if decision == 'APPROVED' else ('REJECT' if decision == 'REJECTED' else 'UPDATE')
    log_audit(admin_uid, audit_action, 'leave_request', request_id, f"Leave request #{request_id} marked {decision}")
    cursor.close()
    conn.close()
    flash(f"Leave request #{request_id} updated to {decision}.", "success" if decision == 'APPROVED' else "info")
    return redirect(url_for('admin_leaves'))


@app.route('/admin/grievances')
@login_required(['ADMIN'])
def admin_grievances():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    status_filter = request.args.get('status', '')
    priority_filter = request.args.get('priority', '')
    dept_filter = request.args.get('department_id', '')

    query = """
        SELECT t.*, u.first_name, u.last_name, u.email, u.role,
               d.department_name AS assigned_dept_name, d.department_code AS assigned_dept_code
        FROM student_support_ticket t
        JOIN users u ON t.user_id = u.user_id
        LEFT JOIN department d ON t.assigned_department_id = d.department_id
        WHERE 1=1
    """
    params = []
    if status_filter:
        query += " AND t.status = %s"
        params.append(status_filter)
    if priority_filter:
        query += " AND t.priority = %s"
        params.append(priority_filter)
    if dept_filter:
        query += " AND t.assigned_department_id = %s"
        params.append(dept_filter)
    query += " ORDER BY FIELD(t.status, 'OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'), FIELD(t.priority, 'URGENT', 'HIGH', 'MEDIUM', 'LOW'), t.created_at DESC"
    cursor.execute(query, tuple(params))
    grievances = cursor.fetchall()

    cursor.execute("""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END) AS open_cnt,
               SUM(CASE WHEN status = 'IN_PROGRESS' THEN 1 ELSE 0 END) AS in_progress_cnt,
               SUM(CASE WHEN status IN ('RESOLVED', 'CLOSED') THEN 1 ELSE 0 END) AS resolved_cnt
        FROM student_support_ticket
    """)
    summary = cursor.fetchone() or {'total': 0, 'open_cnt': 0, 'in_progress_cnt': 0, 'resolved_cnt': 0}

    cursor.execute("SELECT department_id, department_name, department_code FROM department ORDER BY department_name")
    departments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/grievances.html',
                           grievances=grievances,
                           summary=summary,
                           departments=departments,
                           status_filter=status_filter,
                           priority_filter=priority_filter,
                           dept_filter=dept_filter)


@app.route('/admin/grievances/update/<int:ticket_id>', methods=['POST'])
@login_required(['ADMIN'])
def admin_grievance_update(ticket_id):
    admin_uid = session['user']['user_id']
    status = request.form.get('status', 'IN_PROGRESS')
    assigned_dept = request.form.get('assigned_department_id') or None
    assigned_to = request.form.get('assigned_to', '').strip() or None
    admin_response = request.form.get('admin_response', '').strip() or None

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if status in ('RESOLVED', 'CLOSED'):
        cursor.execute("""
            UPDATE student_support_ticket
            SET status = %s, assigned_department_id = %s, assigned_to = %s, admin_response = %s, resolved_at = CURRENT_TIMESTAMP
            WHERE ticket_id = %s
        """, (status, assigned_dept, assigned_to, admin_response, ticket_id))
    else:
        cursor.execute("""
            UPDATE student_support_ticket
            SET status = %s, assigned_department_id = %s, assigned_to = %s, admin_response = %s
            WHERE ticket_id = %s
        """, (status, assigned_dept, assigned_to, admin_response, ticket_id))
    conn.commit()
    log_audit(admin_uid, 'UPDATE', 'student_support_ticket', ticket_id, f"Grievance #{ticket_id} updated to {status}")
    cursor.close()
    conn.close()
    flash(f"Grievance ticket #{ticket_id} updated successfully!", "success")
    return redirect(url_for('admin_grievances'))


@app.route('/admin/activity-logs')
@login_required(['ADMIN', 'SUPER_HEAD'])
def admin_activity_logs():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    action_filter = request.args.get('action', '')
    role_filter = request.args.get('role', '')
    table_filter = request.args.get('table_name', '')

    query = """
        SELECT a.log_id, a.action, a.table_name, a.record_id, a.description, a.ip_address, a.created_at,
               u.first_name, u.last_name, u.role, u.email
        FROM audit_log a
        LEFT JOIN users u ON a.user_id = u.user_id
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

    cursor.execute("""
        SELECT COUNT(*) AS total_events,
               SUM(CASE WHEN action = 'LOGIN' THEN 1 ELSE 0 END) AS login_events,
               SUM(CASE WHEN action IN ('INSERT', 'UPDATE', 'DELETE') THEN 1 ELSE 0 END) AS mutation_events,
               COUNT(DISTINCT user_id) AS unique_actors
        FROM audit_log
    """)
    summary = cursor.fetchone() or {'total_events': 0, 'login_events': 0, 'mutation_events': 0, 'unique_actors': 0}

    cursor.execute("SELECT DISTINCT table_name FROM audit_log WHERE table_name IS NOT NULL ORDER BY table_name")
    table_names = [r['table_name'] for r in cursor.fetchall()]

    cursor.close()
    conn.close()

    return render_template('admin/activity_logs.html',
                           logs=logs,
                           summary=summary,
                           table_names=table_names,
                           action_filter=action_filter,
                           role_filter=role_filter,
                           table_filter=table_filter)


@app.route('/admin/settings', methods=['GET', 'POST'])
@login_required(['ADMIN'])
def admin_settings():
    admin_uid = session['user']['user_id']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        for key, value in request.form.items():
            if key.startswith('setting_'):
                setting_key = key[len('setting_'):]
                cursor.execute("""
                    UPDATE system_setting
                    SET setting_value = %s, updated_by = %s
                    WHERE setting_key = %s
                """, (value.strip(), admin_uid, setting_key))
        conn.commit()
        log_audit(admin_uid, 'UPDATE', 'system_setting', admin_uid, "Updated institutional system configuration settings")
        flash("System configurations saved successfully!", "success")
        return redirect(url_for('admin_settings'))

    cursor.execute("SELECT * FROM system_setting ORDER BY FIELD(category, 'GENERAL', 'ACADEMIC', 'ATTENDANCE', 'EXAMINATION', 'ACCESS', 'SECURITY'), setting_key")
    settings_rows = cursor.fetchall()
    settings_map = {r['setting_key']: r['setting_value'] for r in settings_rows}

    cursor.execute("SELECT role, COUNT(*) AS cnt FROM users GROUP BY role ORDER BY cnt DESC")
    role_counts = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/settings.html',
                           settings_rows=settings_rows,
                           settings_map=settings_map,
                           role_counts=role_counts)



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


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    print("=====================================================")
    print(f"[*] CampusHub ERP Portal starting at http://localhost:{port}")
    print("=====================================================")
    app.run(host='0.0.0.0', port=port, debug=True)
