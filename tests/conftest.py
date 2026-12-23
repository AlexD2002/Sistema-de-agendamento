"""Testes de integração: precisam de um PostgreSQL de teste VAZIO (as tabelas são limpas).

    TEST_DATABASE_URL=postgresql://postgres@localhost:5432/studio_test pytest
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DB = os.environ.get("TEST_DATABASE_URL")
ADMIN = {"email": "admin@teste.com", "password": "senha-admin-de-teste"}

if not TEST_DB:
    print("\n[tests] TEST_DATABASE_URL não definida: testes de integração ignorados.\n")
    collect_ignore_glob = ["test_*.py"]
else:
    os.environ.update({
        "DATABASE_URL": TEST_DB,
        "APP_ENV": "development",
        "SECRET_KEY": "x" * 64,
        "ADMIN_EMAIL": ADMIN["email"],
        "ADMIN_PASSWORD": ADMIN["password"],
        "ADMIN_PASSWORD_HASH": "",
    })


@pytest.fixture
def app():
    from database.connection import get_db
    from web.app import create_app

    app = create_app({"TESTING": True, "RATELIMIT_ENABLED": False})
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("TRUNCATE users, appointments, blocked_slots, mfa_totp RESTART IDENTITY CASCADE")
    conn.commit()
    conn.close()
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_client(app):
    return app.test_client


@pytest.fixture
def register():
    def _register(c, email="cliente@teste.com", phone="(81) 9 8888-7777",
                  password="senha-forte-1", name="Cliente Teste"):
        return c.post("/api/auth/register",
                      json={"name": name, "phone": phone, "email": email, "password": password})
    return _register


@pytest.fixture
def admin(make_client):
    c = make_client()
    r = c.post("/api/auth/admin-login", json=ADMIN)
    assert r.status_code == 200, r.get_json()
    return c


@pytest.fixture
def user(make_client, register):
    c = make_client()
    r = register(c)
    assert r.status_code == 201, r.get_json()
    return c
