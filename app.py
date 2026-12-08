import os
from flask import Flask
from middlewares.auth_middleware import inject_global_data
from middlewares.error_middleware import register_error_handlers
from routes import register_routes


def create_app():
    application = Flask(__name__)
    application.secret_key = os.environ.get(
        "FLASK_SECRET_KEY", "campushub_enterprise_secret_2026_x89q"
    )
    application.context_processor(inject_global_data)
    register_error_handlers(application)
    register_routes(application)
    return application


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    print(f"CampusHub ERP Portal running at http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
