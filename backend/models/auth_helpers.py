from functools import wraps
from flask import jsonify, session


def only_digits(value: str) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Não autenticado."}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            return jsonify({"error": "Acesso restrito ao profissional."}), 403
        return fn(*args, **kwargs)
    return wrapper
