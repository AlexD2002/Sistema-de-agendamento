import os
import uuid
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database.connection import get_db
from backend.models.auth_helpers import only_digits

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@studiovital.com").lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")


@auth_bp.get("/session")
def get_session():
    if session.get("role") == "admin":
        return jsonify({"role": "admin", "email": ADMIN_EMAIL})
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"role": None, "user": None})
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, phone, email, provider FROM users WHERE id = %s", (user_id,))
            user = cur.fetchone()
        return jsonify({"role": "client", "user": user} if user else {"role": None, "user": None})
    finally:
        conn.close()


@auth_bp.post("/register")
def register():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not name or not email or len(only_digits(phone)) < 10 or len(password) < 6:
        return jsonify({"error": "Dados inválidos."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cur.fetchone():
                return jsonify({"error": "E-mail já cadastrado."}), 409
            user_id = f"u-{uuid.uuid4().hex[:10]}"
            cur.execute(
                "INSERT INTO users (id, name, phone, email, password_hash, provider) VALUES (%s,%s,%s,%s,%s,'local') RETURNING id, name, phone, email, provider",
                (user_id, name, phone, email, generate_password_hash(password)),
            )
            user = cur.fetchone()
        conn.commit()
        session.clear()
        session["role"] = "client"
        session["user_id"] = user["id"]
        return jsonify({"role": "client", "user": user}), 201
    finally:
        conn.close()


@auth_bp.post("/login")
def login():
    data = request.get_json(force=True) or {}
    identifier = (data.get("identifier") or "").strip().lower()
    password = data.get("password") or ""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM users WHERE lower(email) = %s", (identifier,))
            user = cur.fetchone()
            if not user and only_digits(identifier):
                cur.execute("SELECT * FROM users")
                for row in cur.fetchall():
                    if only_digits(row["phone"]) == only_digits(identifier):
                        user = row
                        break
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Credenciais inválidas."}), 401
        session.clear()
        session["role"] = "client"
        session["user_id"] = user["id"]
        return jsonify({"role": "client", "user": {k: user[k] for k in ("id", "name", "phone", "email", "provider")}})
    finally:
        conn.close()


@auth_bp.post("/google-sim")
def google_sim():
    data = request.get_json(force=True) or {}
    phone = (data.get("phone") or "").strip()
    if len(only_digits(phone)) < 10:
        return jsonify({"error": "Informe um WhatsApp válido."}), 400
    email, name = "mariana.silva@gmail.com", "Mariana Silva"
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s", (email,))
            row = cur.fetchone()
            if row:
                user_id = row["id"]
                cur.execute(
                    "UPDATE users SET phone = %s WHERE id = %s", (phone, user_id))
            else:
                user_id = f"u-google-{uuid.uuid4().hex[:8]}"
                cur.execute(
                    "INSERT INTO users (id, name, phone, email, password_hash, provider) VALUES (%s,%s,%s,%s,%s,'google')",
                    (user_id, name, phone, email,
                     generate_password_hash(uuid.uuid4().hex)),
                )
        conn.commit()
        session.clear()
        session["role"] = "client"
        session["user_id"] = user_id
        return jsonify({"role": "client", "user": {"id": user_id, "name": name, "phone": phone, "email": email, "provider": "google"}})
    finally:
        conn.close()


@auth_bp.post("/admin-login")
def admin_login():
    data = request.get_json(force=True) or {}
    if (data.get("email") or "").strip().lower() != ADMIN_EMAIL or (data.get("password") or "") != ADMIN_PASSWORD:
        return jsonify({"error": "Credenciais administrativas inválidas."}), 401
    session.clear()
    session["role"] = "admin"
    return jsonify({"role": "admin", "email": ADMIN_EMAIL})


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})
