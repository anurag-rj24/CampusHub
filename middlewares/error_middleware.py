from flask import jsonify, render_template, request


def register_error_handlers(app):
    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"status": "error", "code": 404, "message": "Resource not found"}), 404
        return render_template("portal_select.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"status": "error", "code": 500, "message": "Internal server error"}), 500
        return render_template("portal_select.html"), 500
