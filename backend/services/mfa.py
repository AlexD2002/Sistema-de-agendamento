"""Verificação em duas etapas com Google Authenticator (TOTP, RFC 6238).

Funciona com qualquer app compatível: Google Authenticator, Microsoft Authenticator, Authy, 1Password...

Cada conta é identificada por um "principal": "admin" para o painel profissional,
ou "user:<id>" para clientes. Os dados ficam na tabela mfa_totp.
"""
import base64
import hmac
import time

import pyotp
import qrcode
import qrcode.image.svg
from flask import current_app

VALID_WINDOW = 1        # aceita o código de 30s antes/depois (relógio do celular adiantado/atrasado)
MAX_FAILURES = 5        # erros seguidos antes de bloquear
LOCK_MINUTES = 15


class MfaError(Exception):
    pass


def admin_principal() -> str:
    return "admin"


def user_principal(user_id: str) -> str:
    return f"user:{user_id}"


def is_enabled(cur, principal: str) -> bool:
    cur.execute("SELECT enabled FROM mfa_totp WHERE principal = %s", (principal,))
    row = cur.fetchone()
    return bool(row and row["enabled"])


def qr_svg_data_uri(data: str) -> str:
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    svg = img.to_string(encoding="unicode")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def start_setup(cur, principal: str, account_label: str) -> dict:
    """Gera (ou regera) um segredo ainda não ativado e devolve o QR code para o app."""
    if is_enabled(cur, principal):
        raise MfaError("A verificação em duas etapas já está ativa.")
    secret = pyotp.random_base32(32)
    cur.execute(
        """
        INSERT INTO mfa_totp (principal, secret, enabled) VALUES (%s, %s, FALSE)
        ON CONFLICT (principal) DO UPDATE
           SET secret = EXCLUDED.secret, last_used_step = NULL, failed_attempts = 0,
               locked_until = NULL, created_at = NOW()
         WHERE mfa_totp.enabled = FALSE
        """,
        (principal, secret),
    )
    if cur.rowcount == 0:
        raise MfaError("A verificação em duas etapas já está ativa.")
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=account_label, issuer_name=current_app.config.get("MFA_ISSUER", "STUDIO VITAL"))
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg_data_uri(uri)}


def _normalize(code) -> str | None:
    if not isinstance(code, (str, int)):
        return None
    code = "".join(ch for ch in str(code) if not ch.isspace() and ch != "-")
    return code if len(code) == 6 and code.isdigit() else None


def _matching_step(secret: str, code: str) -> int | None:
    totp = pyotp.TOTP(secret)
    now = time.time()
    current = totp.timecode(now)
    for offset in range(-VALID_WINDOW, VALID_WINDOW + 1):
        if hmac.compare_digest(totp.at(now, counter_offset=offset), code):
            return current + offset
    return None


def verify_code(cur, principal: str, code, require_enabled: bool = True) -> tuple[bool, str | None]:
    """Confere o código. O chamador DEVE dar commit mesmo quando falha (conta as tentativas)."""
    cur.execute(
        """
        SELECT secret, enabled, last_used_step, failed_attempts,
               (locked_until IS NOT NULL AND locked_until > NOW()) AS locked,
               CEIL(EXTRACT(EPOCH FROM (locked_until - NOW())) / 60)::int AS locked_minutes
          FROM mfa_totp WHERE principal = %s FOR UPDATE
        """,
        (principal,),
    )
    rec = cur.fetchone()
    if not rec or (require_enabled and not rec["enabled"]):
        return False, "Verificação em duas etapas não configurada."
    if rec["locked"]:
        return False, f"Muitas tentativas erradas. Tente de novo em {max(1, rec['locked_minutes'] or 1)} min."

    normalized = _normalize(code)
    step = _matching_step(rec["secret"], normalized) if normalized else None
    replay = step is not None and rec["last_used_step"] is not None and step <= rec["last_used_step"]
    if step is None or replay:
        failures = rec["failed_attempts"] + 1
        if failures >= MAX_FAILURES:
            cur.execute(
                "UPDATE mfa_totp SET failed_attempts = 0, locked_until = NOW() + make_interval(mins => %s) WHERE principal = %s",
                (LOCK_MINUTES, principal),
            )
            return False, f"Muitas tentativas erradas. Tente de novo em {LOCK_MINUTES} min."
        cur.execute("UPDATE mfa_totp SET failed_attempts = %s WHERE principal = %s", (failures, principal))
        if replay:
            return False, "Este código já foi usado. Aguarde o próximo código no app."
        return False, "Código inválido."

    cur.execute(
        "UPDATE mfa_totp SET last_used_step = %s, failed_attempts = 0, locked_until = NULL WHERE principal = %s",
        (step, principal),
    )
    return True, None


def enable(cur, principal: str, code) -> tuple[bool, str | None]:
    cur.execute("SELECT enabled FROM mfa_totp WHERE principal = %s", (principal,))
    rec = cur.fetchone()
    if not rec:
        return False, "Gere o QR code antes de ativar."
    if rec["enabled"]:
        return False, "A verificação em duas etapas já está ativa."
    ok, err = verify_code(cur, principal, code, require_enabled=False)
    if ok:
        cur.execute("UPDATE mfa_totp SET enabled = TRUE, enabled_at = NOW() WHERE principal = %s", (principal,))
    return ok, err


def disable(cur, principal: str, code) -> tuple[bool, str | None]:
    ok, err = verify_code(cur, principal, code, require_enabled=True)
    if ok:
        cur.execute("DELETE FROM mfa_totp WHERE principal = %s", (principal,))
    return ok, err


def reset(cur, principal: str) -> bool:
    cur.execute("DELETE FROM mfa_totp WHERE principal = %s", (principal,))
    return cur.rowcount > 0
