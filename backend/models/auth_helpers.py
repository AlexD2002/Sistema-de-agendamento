import time
from functools import wraps

from flask import current_app, jsonify, request, session


def only_digits(value) -> str:
    return "".join(ch for ch in (value if isinstance(value, str) else "") if ch.isdigit())


def json_body() -> dict:
    """Corpo JSON como dict (nunca levanta exceção; o CSRF guard já exige application/json)."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def get_str(data: dict, key: str, max_len: int) -> str | None:
    """Texto aparado; None se não for string ou for maior que max_len."""
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if len(value) <= max_len else None


def admin_session_valid() -> bool:
    if session.get("role") != "admin":
        return False
    max_age = current_app.config.get("ADMIN_SESSION_MAX_AGE", 8 * 3600)
    return time.time() - session.get("auth_at", 0) <= max_age


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") != "client" or not session.get("user_id"):
            return jsonify({"error": "Não autenticado."}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            return jsonify({"error": "Acesso restrito ao profissional."}), 403
        if not admin_session_valid():
            session.clear()
            return jsonify({"error": "Sessão expirada. Entre novamente."}), 401
        return fn(*args, **kwargs)
    return wrapper


def authenticated_required(fn):
    """Cliente logado ou admin com sessão válida."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") == "admin":
            if not admin_session_valid():
                session.clear()
                return jsonify({"error": "Sessão expirada. Entre novamente."}), 401
        elif session.get("role") != "client" or not session.get("user_id"):
            return jsonify({"error": "Não autenticado."}), 401
        return fn(*args, **kwargs)
    return wrapper
