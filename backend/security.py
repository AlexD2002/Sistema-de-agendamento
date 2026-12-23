"""Proteções transversais: CSRF, cabeçalhos de segurança e respostas de erro em JSON."""
from urllib.parse import urlsplit

from flask import jsonify, request
from werkzeug.exceptions import HTTPException

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _same_origin(url: str) -> bool:
    try:
        return urlsplit(url).netloc.lower() == request.host.lower()
    except ValueError:
        return False


def init_security(app):
    @app.before_request
    def csrf_guard():
        if request.method in SAFE_METHODS or not request.path.startswith("/api/"):
            return None
        # Formulários de outro site não conseguem enviar application/json sem preflight CORS,
        # então exigir JSON bloqueia CSRF clássico (antes, force=True aceitava text/plain).
        if not request.is_json:
            return jsonify({"error": "Envie os dados como application/json."}), 415
        origin = request.headers.get("Origin") or request.headers.get("Referer")
        if origin and not _same_origin(origin):
            return jsonify({"error": "Origem da requisição não permitida."}), 403
        return None

    @app.after_request
    def security_headers(resp):
        h = resp.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "same-origin")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        # CSP mínima que não quebra o Tailwind via CDN nem os onclick atuais.
        h.setdefault(
            "Content-Security-Policy",
            "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'",
        )
        if app.config.get("SESSION_COOKIE_SECURE") and request.is_secure:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(HTTPException)
    def http_error(err):
        if not request.path.startswith("/api/"):
            return err
        messages = {
            404: "Recurso não encontrado.",
            405: "Método não permitido.",
            413: "Requisição grande demais.",
            429: "Muitas tentativas. Aguarde um pouco e tente de novo.",
        }
        return jsonify({"error": messages.get(err.code, err.description or "Erro na requisição.")}), err.code

    @app.errorhandler(Exception)
    def unhandled_error(err):
        app.logger.exception("Erro não tratado em %s %s", request.method, request.path)
        if request.path.startswith("/api/"):
            return jsonify({"error": "Erro interno. Tente novamente."}), 500
        return "Erro interno.", 500
