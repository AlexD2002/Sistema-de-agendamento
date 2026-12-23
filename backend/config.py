"""Configuração central lida das variáveis de ambiente (.env é carregado em web/app.py).

Regra geral: o padrão é o modo PRODUÇÃO, que falha fechado. Para desenvolvimento local,
defina APP_ENV=development no .env.
"""
import logging
import os
import secrets
from datetime import timedelta

log = logging.getLogger("studio_vital")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on", "sim")


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def build_config() -> dict:
    app_env = os.environ.get("APP_ENV", "production").strip().lower()
    is_dev = app_env in ("development", "dev", "local")

    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if not secret_key:
        if not is_dev:
            raise RuntimeError(
                "SECRET_KEY não definida. Gere uma com: "
                "python -c \"import secrets; print(secrets.token_hex(32))\" "
                "e coloque no ambiente (ou use APP_ENV=development localmente)."
            )
        secret_key = secrets.token_hex(32)
        log.warning("SECRET_KEY ausente: usando chave aleatória (sessões caem a cada reinício).")
    elif len(secret_key) < 32 and not is_dev:
        raise RuntimeError("SECRET_KEY muito curta: use pelo menos 32 caracteres aleatórios.")

    admin_password = os.environ.get("ADMIN_PASSWORD", "")
    admin_password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "").strip()
    if admin_password and not admin_password_hash and len(admin_password) < 12 and not is_dev:
        log.warning("ADMIN_PASSWORD tem menos de 12 caracteres. Prefira ADMIN_PASSWORD_HASH com uma senha forte.")

    secure_cookie = env_bool("SESSION_COOKIE_SECURE", default=not is_dev)

    return {
        "APP_ENV": app_env,
        "IS_DEV": is_dev,
        "SECRET_KEY": secret_key,
        # Sessão
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": secure_cookie,
        "PERMANENT_SESSION_LIFETIME": timedelta(days=7),
        "ADMIN_SESSION_MAX_AGE": env_int("ADMIN_SESSION_HOURS", 8) * 3600,
        "MFA_PENDING_SECONDS": 300,
        # Limites de requisição
        "MAX_CONTENT_LENGTH": 64 * 1024,
        "RATELIMIT_STORAGE_URI": os.environ.get("RATELIMIT_STORAGE_URI", "memory://"),
        "RATELIMIT_HEADERS_ENABLED": True,
        # Atrás de proxy, sem isso todos os clientes "têm o mesmo IP" e dividem o limite de login.
        # O Render define RENDER=true automaticamente.
        "TRUST_PROXY": env_int("TRUST_PROXY", 1 if os.environ.get("RENDER") else 0),
        # Admin
        "ADMIN_EMAIL": os.environ.get("ADMIN_EMAIL", "admin@studiovital.com").strip().lower(),
        "ADMIN_PASSWORD": admin_password,
        "ADMIN_PASSWORD_HASH": admin_password_hash,
        # Negócio
        "STUDIO_TZ": os.environ.get("STUDIO_TZ", "America/Recife"),
        "BOOKING_MAX_DAYS_AHEAD": env_int("BOOKING_MAX_DAYS_AHEAD", 120),
        "MAX_ACTIVE_APPOINTMENTS_PER_USER": env_int("MAX_ACTIVE_APPOINTMENTS_PER_USER", 5),
        "MFA_ISSUER": os.environ.get("MFA_ISSUER", "STUDIO VITAL"),
        # Login Google simulado: só para testes locais. Nunca habilite em produção.
        "ENABLE_GOOGLE_SIM": env_bool("ENABLE_GOOGLE_SIM", default=is_dev),
    }
