import hmac
import re
import time
import uuid

from flask import Blueprint, current_app, jsonify, session
from psycopg2 import errors as pg_errors
from werkzeug.security import check_password_hash, generate_password_hash

from backend.extensions import limiter
from backend.models.auth_helpers import (
    admin_session_valid, authenticated_required, get_str, json_body, only_digits,
)
from backend.services import mfa
from database.connection import get_db

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PUBLIC_USER_FIELDS = ("id", "name", "phone", "email", "provider")
# Hash fictício: quando o usuário não existe, ainda gastamos o mesmo tempo verificando senha,
# para não revelar pelo tempo de resposta quais e-mails/telefones estão cadastrados.
_DUMMY_HASH = generate_password_hash("senha-ficticia-para-tempo-constante")


def _public(user) -> dict:
    return {k: user[k] for k in PUBLIC_USER_FIELDS}


def _admin_configured() -> bool:
    cfg = current_app.config
    return bool(cfg.get("ADMIN_PASSWORD_HASH") or cfg.get("ADMIN_PASSWORD"))


def _check_admin_password(password: str) -> bool:
    cfg = current_app.config
    if cfg.get("ADMIN_PASSWORD_HASH"):
        try:
            return check_password_hash(cfg["ADMIN_PASSWORD_HASH"], password)
        except ValueError:
            current_app.logger.error("ADMIN_PASSWORD_HASH inválido.")
            return False
    return hmac.compare_digest(password.encode("utf-8"), cfg.get("ADMIN_PASSWORD", "").encode("utf-8"))


def _complete_login(role: str, user_id: str | None = None):
    session.clear()
    session["role"] = role
    if user_id:
        session["user_id"] = user_id
    session["auth_at"] = int(time.time())


def _begin_mfa(role: str, user_id: str | None = None):
    session.clear()
    session["mfa_pending"] = {
        "role": role,
        "user_id": user_id,
        "exp": int(time.time()) + current_app.config.get("MFA_PENDING_SECONDS", 300),
    }
    return jsonify({"mfa_required": True, "role": role})


def _finish_login_or_mfa(cur, role: str, user=None):
    principal = mfa.admin_principal() if role == "admin" else mfa.user_principal(user["id"])
    if mfa.is_enabled(cur, principal):
        return _begin_mfa(role, user["id"] if user else None)
    _complete_login(role, user["id"] if user else None)
    if role == "admin":
        return jsonify({"role": "admin", "email": current_app.config["ADMIN_EMAIL"], "mfa_enabled": False})
    return jsonify({"role": "client", "user": _public(user), "mfa_enabled": False})


@auth_bp.get("/session")
def get_session():
    features = {"google_sim": bool(current_app.config.get("ENABLE_GOOGLE_SIM"))}
    role = session.get("role")
    if role == "admin" and not admin_session_valid():
        session.clear()
        role = None
    conn = None
    try:
        if role == "admin":
            conn = get_db()
            with conn.cursor() as cur:
                enabled = mfa.is_enabled(cur, mfa.admin_principal())
            return jsonify({"role": "admin", "email": current_app.config["ADMIN_EMAIL"],
                            "mfa_enabled": enabled, "features": features})
        user_id = session.get("user_id") if role == "client" else None
        if not user_id:
            return jsonify({"role": None, "user": None, "features": features})
        conn = get_db()
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, phone, email, provider FROM users WHERE id = %s", (user_id,))
            user = cur.fetchone()
            if not user:
                session.clear()
                return jsonify({"role": None, "user": None, "features": features})
            enabled = mfa.is_enabled(cur, mfa.user_principal(user_id))
        return jsonify({"role": "client", "user": user, "mfa_enabled": enabled, "features": features})
    finally:
        if conn:
            conn.close()


@auth_bp.post("/register")
@limiter.limit("5 per minute;30 per hour")
def register():
    data = json_body()
    name = get_str(data, "name", 120)
    phone = get_str(data, "phone", 30)
    email = (get_str(data, "email", 254) or "").lower()
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    if not name or len(name) < 2:
        return jsonify({"error": "Informe seu nome."}), 400
    if not email or not EMAIL_RE.match(email):
        return jsonify({"error": "E-mail inválido."}), 400
    if phone is None or not 10 <= len(only_digits(phone)) <= 13:
        return jsonify({"error": "Informe um WhatsApp válido com DDD."}), 400
    if not 8 <= len(password) <= 256:
        return jsonify({"error": "A senha precisa ter pelo menos 8 caracteres."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE lower(email) = %s", (email,))
            if cur.fetchone():
                return jsonify({"error": "E-mail já cadastrado."}), 409
            user_id = f"u-{uuid.uuid4().hex[:12]}"
            try:
                cur.execute(
                    "INSERT INTO users (id, name, phone, email, password_hash, provider) VALUES (%s,%s,%s,%s,%s,'local') RETURNING id, name, phone, email, provider",
                    (user_id, name, phone, email, generate_password_hash(password)),
                )
            except pg_errors.UniqueViolation:
                conn.rollback()
                return jsonify({"error": "E-mail já cadastrado."}), 409
            user = cur.fetchone()
        conn.commit()
        _complete_login("client", user["id"])
        return jsonify({"role": "client", "user": user, "mfa_enabled": False}), 201
    finally:
        conn.close()


@auth_bp.post("/login")
@limiter.limit("10 per minute;50 per hour")
def login():
    data = json_body()
    identifier = (get_str(data, "identifier", 254) or "").lower()
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    if not identifier or not password or len(password) > 256:
        return jsonify({"error": "Credenciais inválidas."}), 401
    conn = get_db()
    try:
        with conn.cursor() as cur:
            rows = []
            if "@" in identifier:
                cur.execute("SELECT * FROM users WHERE lower(email) = %s", (identifier,))
                rows = cur.fetchall()
            else:
                digits = only_digits(identifier)
                if len(digits) >= 10:
                    candidates = {digits}
                    if digits.startswith("55") and len(digits) in (12, 13):
                        candidates.add(digits[2:])  # aceita o número digitado com +55
                    # Antes: carregava TODOS os usuários (com hash de senha) na memória a cada login.
                    cur.execute(
                        r"SELECT * FROM users WHERE regexp_replace(phone, '\D', '', 'g') = ANY(%s) LIMIT 5",
                        (list(candidates),),
                    )
                    rows = cur.fetchall()
            user = next((r for r in rows if check_password_hash(r["password_hash"], password)), None)
            if not rows:
                check_password_hash(_DUMMY_HASH, password)
            if not user:
                return jsonify({"error": "Credenciais inválidas."}), 401
            return _finish_login_or_mfa(cur, "client", user)
    finally:
        conn.close()


@auth_bp.post("/google-sim")
@limiter.limit("10 per minute")
def google_sim():
    # Simulação de login Google para testes. Em produção ela permitia que QUALQUER pessoa
    # entrasse na mesma conta e trocasse o telefone dela, por isso fica desligada.
    if not current_app.config.get("ENABLE_GOOGLE_SIM"):
        return jsonify({"error": "Login com Google indisponível."}), 404
    data = json_body()
    phone = get_str(data, "phone", 30)
    if phone is None or not 10 <= len(only_digits(phone)) <= 13:
        return jsonify({"error": "Informe um WhatsApp válido."}), 400
    email, name = "mariana.silva@gmail.com", "Mariana Silva"
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cur.fetchone()
            if user:
                cur.execute("UPDATE users SET phone = %s WHERE id = %s RETURNING *", (phone, user["id"]))
            else:
                cur.execute(
                    "INSERT INTO users (id, name, phone, email, password_hash, provider) VALUES (%s,%s,%s,%s,%s,'google') RETURNING *",
                    (f"u-google-{uuid.uuid4().hex[:8]}", name, phone, email, generate_password_hash(uuid.uuid4().hex)),
                )
            user = cur.fetchone()
            resp = _finish_login_or_mfa(cur, "client", user)
        conn.commit()
        return resp
    finally:
        conn.close()


@auth_bp.post("/admin-login")
@limiter.limit("5 per minute;20 per hour")
def admin_login():
    if not _admin_configured():
        return jsonify({"error": "Login profissional desativado: defina ADMIN_PASSWORD_HASH (ou ADMIN_PASSWORD) no servidor."}), 503
    data = json_body()
    email = (get_str(data, "email", 254) or "").lower()
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    email_ok = hmac.compare_digest(email.encode("utf-8"), current_app.config["ADMIN_EMAIL"].encode("utf-8"))
    password_ok = _check_admin_password(password[:256])  # sempre verifica, mesmo com e-mail errado
    if not (email_ok and password_ok):
        return jsonify({"error": "Credenciais administrativas inválidas."}), 401
    conn = get_db()
    try:
        with conn.cursor() as cur:
            return _finish_login_or_mfa(cur, "admin")
    finally:
        conn.close()


@auth_bp.post("/mfa/verify")
@limiter.limit("10 per minute;60 per hour")
def mfa_verify():
    pending = session.get("mfa_pending")
    if not isinstance(pending, dict) or pending.get("exp", 0) < time.time():
        session.pop("mfa_pending", None)
        return jsonify({"error": "A verificação expirou. Faça login novamente."}), 401
    role, user_id = pending.get("role"), pending.get("user_id")
    principal = mfa.admin_principal() if role == "admin" else mfa.user_principal(user_id)
    code = json_body().get("code")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            ok, err = mfa.verify_code(cur, principal, code)
            conn.commit()  # grava tentativas erradas / último código usado
            if not ok:
                return jsonify({"error": err}), 401
            if role == "admin":
                _complete_login("admin")
                return jsonify({"role": "admin", "email": current_app.config["ADMIN_EMAIL"], "mfa_enabled": True})
            cur.execute("SELECT id, name, phone, email, provider FROM users WHERE id = %s", (user_id,))
            user = cur.fetchone()
            if not user:
                session.clear()
                return jsonify({"error": "Conta não encontrada."}), 401
            _complete_login("client", user_id)
            return jsonify({"role": "client", "user": user, "mfa_enabled": True})
    finally:
        conn.close()


def _current_principal(cur):
    if session.get("role") == "admin":
        return mfa.admin_principal(), current_app.config["ADMIN_EMAIL"]
    cur.execute("SELECT email FROM users WHERE id = %s", (session.get("user_id"),))
    row = cur.fetchone()
    return mfa.user_principal(session["user_id"]), (row["email"] if row else session["user_id"])


@auth_bp.post("/mfa/setup")
@authenticated_required
@limiter.limit("10 per minute")
def mfa_setup():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            principal, label = _current_principal(cur)
            try:
                data = mfa.start_setup(cur, principal, label)
            except mfa.MfaError as exc:
                return jsonify({"error": str(exc)}), 409
        conn.commit()
        return jsonify(data)
    finally:
        conn.close()


@auth_bp.post("/mfa/enable")
@authenticated_required
@limiter.limit("10 per minute")
def mfa_enable():
    code = json_body().get("code")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            principal, _ = _current_principal(cur)
            ok, err = mfa.enable(cur, principal, code)
        conn.commit()
        return jsonify({"mfa_enabled": True}) if ok else (jsonify({"error": err}), 400)
    finally:
        conn.close()


@auth_bp.post("/mfa/disable")
@authenticated_required
@limiter.limit("10 per minute")
def mfa_disable():
    code = json_body().get("code")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            principal, _ = _current_principal(cur)
            ok, err = mfa.disable(cur, principal, code)
        conn.commit()
        return jsonify({"mfa_enabled": False}) if ok else (jsonify({"error": err}), 400)
    finally:
        conn.close()


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})
