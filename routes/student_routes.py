import datetime
from flask import render_template, request, redirect, url_for, session, flash
from configs.database import get_db
from utils.db_helpers import get_student_row
from middlewares.auth_middleware import login_required, log_audit


def register_student_routes(app):
    @app.route('/student')
    @app.route('/student/dashboard')
    @login_required(['STUDENT'])
    def student_dashboard():
        user_id = session['user']['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT s.student_id, s.admission_date, s.student_status, d.department_name, d.department_code
            FROM student s
            JOIN department d ON s.department_id = d.department_id
            WHERE s.user_id = %s
        """, (user_id,))
        student = cursor.fetchone() or {}
        student_id = student.get('student_id', 0)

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

        cursor.execute("""
            SELECT AVG(m.total_marks) AS avg_score,
                   COUNT(m.marks_id) AS total_assessments
            FROM marks m
            WHERE m.student_id = %s
        """, (student_id,))
        marks_stat = cursor.fetchone() or {'avg_score': 0, 'total_assessments': 0}
        avg_score = marks_stat['avg_score'] or 0.0

        cursor.execute("SELECT SUM(credits) AS total_earned_credits FROM mooc_course WHERE student_id = %s AND status = 'COMPLETED'", (student_id,))
        mooc_cr = cursor.fetchone()['total_earned_credits'] or 0
        earned_credits = 96 + mooc_cr
        total_degree_credits = 160
        completion_pct = round((earned_credits / total_degree_credits) * 100, 1)

        cursor.execute("SELECT SUM(due_amount) AS total_due FROM student_fee WHERE student_id = %s", (student_id,))
        fee_stat = cursor.fetchone()
        total_due = fee_stat['total_due'] if fee_stat and fee_stat['total_due'] else 0.0

        cursor.execute("SELECT COUNT(*) AS total_drives FROM drive WHERE drive_status IN ('OPEN', 'UPCOMING')")
        open_drives = cursor.fetchone()['total_drives']

        cursor.execute("SELECT COUNT(*) AS pending_leaves FROM leave_request WHERE user_id = %s AND curr_status IN ('INITIAL_STAGE', 'PROCESSING')", (user_id,))
        pending_leaves = cursor.fetchone()['pending_leaves']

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

        cursor.execute("""
            SELECT notice_id, title, content, target_role, created_at
            FROM notice
            WHERE target_role IN ('ALL', 'STUDENT')
            ORDER BY created_at DESC
            LIMIT 3
        """)
        notices = cursor.fetchall()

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

        cursor.execute("""
            SELECT sub.subject_code, COALESCE(st.completion_pct, 85.0) AS completion_pct
            FROM subject sub
            LEFT JOIN syllabus_tracker st ON sub.subject_id = st.subject_id
            ORDER BY sub.subject_code
            LIMIT 6
        """)
        syllabus_graph_data = cursor.fetchall()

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
            simulated_score = max_marks - 2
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

        cursor.execute("""
            SELECT es.exam_id, es.exam_type, es.exam_date, es.start_time, es.end_time, es.room_no, es.max_marks, es.syllabus_scope,
                   sub.subject_code, sub.subject_name
            FROM exam_schedule es
            JOIN subject sub ON es.subject_id = sub.subject_id
            ORDER BY es.exam_date ASC
        """)
        exam_schedule = cursor.fetchall()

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
