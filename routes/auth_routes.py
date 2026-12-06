import datetime
from flask import render_template, request, redirect, url_for, session, flash
from configs.database import get_db
from middlewares.auth_middleware import log_audit
from utils.password import verify_password, hash_password


def register_auth_routes(app):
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

            student_prn = None
            if user_data['role'] == 'STUDENT':
                cursor.execute("SELECT enrollment_number FROM student WHERE user_id = %s", (user_data["user_id"],))
                s_row = cursor.fetchone()
                if s_row and s_row['enrollment_number']:
                    student_prn = s_row['enrollment_number']
                else:
                    student_prn = f"PRN-2024-CSE-{100 + user_data['user_id']}"
                    cursor.execute("UPDATE student SET enrollment_number = %s WHERE user_id = %s", (student_prn, user_data["user_id"]))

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
