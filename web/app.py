import os
from flask import Flask, render_template
from backend.routes.auth_routes import auth_bp
from backend.routes.booking_routes import booking_bp
from backend.routes.admin_routes import admin_bp
from database.connection import init_db


def create_app():
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/static",
    )
    app.secret_key = os.environ.get("SECRET_KEY", "studio-vital-dev-secret")

    app.register_blueprint(auth_bp)
    app.register_blueprint(booking_bp)
    app.register_blueprint(admin_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/health")
    def health():
        return {"status": "ok", "app": "STUDIO VITAL"}

    with app.app_context():
        init_db()

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port,
            debug=os.environ.get("FLASK_DEBUG") == "1")
