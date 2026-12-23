import os
import sys
from pathlib import Path

# Permite rodar "python web/app.py" da raiz sem precisar de PYTHONPATH=.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:  # o README manda criar um .env, mas antes nada o carregava (valores padrão inseguros eram usados)
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / ".env")
except ImportError:
    pass

import click  # noqa: E402
from flask import Flask, render_template  # noqa: E402
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402

from backend.config import build_config  # noqa: E402
from backend.extensions import limiter  # noqa: E402
from backend.routes.admin_routes import admin_bp  # noqa: E402
from backend.routes.auth_routes import auth_bp  # noqa: E402
from backend.routes.booking_routes import booking_bp  # noqa: E402
from backend.security import init_security  # noqa: E402
from backend.services import mfa  # noqa: E402
from database.connection import get_db, init_db  # noqa: E402


def create_app(config_overrides: dict | None = None):
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/static",
    )
    app.config.from_mapping(build_config())
    if config_overrides:
        app.config.update(config_overrides)

    if app.config["TRUST_PROXY"]:
        # Atrás de proxy (Render, Railway, Nginx...): usa o IP real do cliente para o rate limit
        # e reconhece HTTPS. Defina TRUST_PROXY=1 (número de proxies na frente do app).
        n = app.config["TRUST_PROXY"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n)

    limiter.init_app(app)
    init_security(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(booking_bp)
    app.register_blueprint(admin_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/health")
    def health():
        return {"status": "ok", "app": "STUDIO VITAL"}

    @app.cli.command("reset-mfa")
    @click.argument("conta")
    def reset_mfa_command(conta):
        """Remove a 2FA de uma conta. CONTA = 'admin' ou o e-mail do cliente."""
        conn = get_db()
        try:
            with conn.cursor() as cur:
                if conta.lower() == "admin":
                    principal = mfa.admin_principal()
                else:
                    cur.execute("SELECT id FROM users WHERE lower(email) = %s", (conta.lower(),))
                    row = cur.fetchone()
                    if not row:
                        raise click.ClickException("Cliente não encontrado.")
                    principal = mfa.user_principal(row["id"])
                removed = mfa.reset(cur, principal)
            conn.commit()
        finally:
            conn.close()
        click.echo("2FA removida." if removed else "Essa conta não tinha 2FA.")

    if not app.config.get("SKIP_DB_INIT"):
        with app.app_context():
            init_db()

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # Por padrão só escuta na própria máquina. Nunca use FLASK_DEBUG=1 exposto na rede.
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port,
            debug=os.environ.get("FLASK_DEBUG") == "1")
