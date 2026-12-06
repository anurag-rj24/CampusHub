import datetime
from functools import wraps
from flask import session, flash, redirect, url_for
from services.audit_service import AuditService


def log_audit(user_id, action, table_name, record_id, description):
    try:
        AuditService.log_action(user_id, action, table_name, record_id, description)
    except Exception as exc:
        print(f"Audit Log Error: {exc}")


def inject_global_data():
    user = session.get("user")
    return {
        "current_user": user,
        "now": datetime.datetime.now(),
    }


def login_required(roles=None):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if "user" not in session:
                flash("Please log in to access this portal.", "danger")
                return redirect(url_for("select_role"))
            if roles and session["user"]["role"] not in roles:
                flash(
                    f"Access Denied: You do not have permissions for the {session['user']['role']} portal.",
                    "danger",
                )
                role_dashboards = {
                    "STUDENT": "student_dashboard",
                    "FACULTY": "faculty_dashboard",
                    "ADMIN": "admin_dashboard",
                    "SUPER_HEAD": "super_head_dashboard",
                }
                return redirect(url_for(role_dashboards.get(session["user"]["role"], "select_role")))
            return func(*args, **kwargs)

        return wrapper

    return decorator
