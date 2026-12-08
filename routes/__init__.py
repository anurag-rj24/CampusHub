from routes.auth_routes import register_auth_routes
from routes.student_routes import register_student_routes
from routes.faculty_routes import register_faculty_routes
from routes.admin_routes import register_admin_routes
from routes.super_head_routes import register_super_head_routes
from routes.campus_routes import register_campus_routes


def register_routes(app):
    register_auth_routes(app)
    register_student_routes(app)
    register_faculty_routes(app)
    register_admin_routes(app)
    register_super_head_routes(app)
    register_campus_routes(app)
