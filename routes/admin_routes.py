import datetime
from flask import render_template, request, redirect, url_for, session, flash
from configs.database import get_db
from utils.db_helpers import fetch_departments, fetch_subjects
from middlewares.auth_middleware import login_required, log_audit
from utils.password import hash_password


def register_admin_routes(app):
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
