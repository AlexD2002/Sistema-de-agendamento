from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from flask import Flask
from flask.sessions import SecureCookieSessionInterface

from conftest import ADMIN


def future(days=3):
    return (datetime.now(ZoneInfo("America/Recife")).date() + timedelta(days=days)).isoformat()


def sign_session(secret, data):
    fake = Flask("forja")
    fake.secret_key = secret
    return SecureCookieSessionInterface().get_signing_serializer(fake).dumps(data)


# --- Sessão / segredos ---------------------------------------------------------

def test_cookie_forjado_com_chave_antiga_nao_entra_no_admin(make_client):
    c = make_client()
    c.set_cookie("session", sign_session("studio-vital-dev-secret", {"role": "admin", "auth_at": 9e12}))
    assert c.get("/api/admin/dashboard").status_code == 403


def test_producao_exige_secret_key(monkeypatch):
    from web.app import create_app
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app({"SKIP_DB_INIT": True})


def test_producao_desliga_google_simulado_e_usa_cookie_secure(monkeypatch):
    from web.app import create_app
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "y" * 64)
    app = create_app({"SKIP_DB_INIT": True})
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["ENABLE_GOOGLE_SIM"] is False
    r = app.test_client().post("/api/auth/google-sim", json={"phone": "81999998888"})
    assert r.status_code == 404


def test_admin_sem_senha_configurada_fica_desativado(app, client):
    app.config.update(ADMIN_PASSWORD="", ADMIN_PASSWORD_HASH="")
    r = client.post("/api/auth/admin-login", json={"email": "admin@studiovital.com", "password": "admin123"})
    assert r.status_code == 503


def test_admin_login_certo_e_errado(client):
    assert client.post("/api/auth/admin-login", json={**ADMIN, "password": "errada"}).status_code == 401
    assert client.post("/api/auth/admin-login", json=ADMIN).status_code == 200


def test_admin_com_hash_de_senha(app, client):
    from werkzeug.security import generate_password_hash
    app.config.update(ADMIN_PASSWORD="", ADMIN_PASSWORD_HASH=generate_password_hash("outra-senha-forte"))
    assert client.post("/api/auth/admin-login", json={**ADMIN, "password": "outra-senha-forte"}).status_code == 200


def test_sessao_admin_expira(app, admin):
    with admin.session_transaction() as s:
        s["auth_at"] = 0
    assert admin.get("/api/admin/dashboard").status_code == 401


# --- CSRF / cabeçalhos ---------------------------------------------------------

def test_post_text_plain_e_recusado(admin):
    r = admin.post("/api/admin/blocks/toggle", data='{"date":"2030-01-01","time":"10:00"}', content_type="text/plain")
    assert r.status_code == 415


def test_post_de_outra_origem_e_recusado(admin):
    r = admin.post("/api/admin/blocks/toggle", json={"date": future(), "time": "10:00"},
                   headers={"Origin": "https://site-malicioso.com"})
    assert r.status_code == 403


def test_cabecalhos_de_seguranca(client):
    r = client.get("/")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert client.get("/api/services").headers["Cache-Control"] == "no-store"


def test_rate_limit_no_login(app, client):
    app.config["RATELIMIT_ENABLED"] = True
    from backend.extensions import limiter
    limiter.enabled = True
    try:
        codes = [client.post("/api/auth/login", json={"identifier": "a@b.com", "password": "x"}).status_code
                 for _ in range(12)]
    finally:
        limiter.enabled = False
    assert codes[0] == 401 and codes[-1] == 429


# --- Login / cadastro ----------------------------------------------------------

def test_login_por_telefone_formatado_e_com_55(make_client, register):
    register(make_client())
    for ident in ("81988887777", "(81) 9 8888-7777", "+55 81 98888-7777"):
        r = make_client().post("/api/auth/login", json={"identifier": ident, "password": "senha-forte-1"})
        assert r.status_code == 200, ident


def test_cadastro_valida_campos(client, register):
    assert register(client, password="123456").status_code == 400
    assert register(client, email="nao-e-email").status_code == 400
    assert register(client, name="<b>" * 100).status_code == 400
    assert client.post("/api/auth/register", json={"name": ["x"], "email": "a@b.com"}).status_code == 400


def test_cadastro_email_duplicado(make_client, register):
    assert register(make_client()).status_code == 201
    assert register(make_client(), email="CLIENTE@teste.com").status_code == 409


# --- Agendamento ---------------------------------------------------------------

def test_agendamento_rejeita_datas_invalidas(user):
    for d in ("2001-01-01", "banana", "2030-13-40", future(400)):
        r = user.post("/api/appointments", json={"date": d, "time": "10:00", "service_ids": ["s1"]})
        assert r.status_code == 400, d


def test_agendamento_rejeita_service_ids_ruins_sem_erro_500(user):
    for ids in ("s1", {"a": 1}, [], ["s1", "nao-existe"], [1, 2]):
        r = user.post("/api/appointments", json={"date": future(), "time": "10:00", "service_ids": ids})
        assert r.status_code == 400, ids


def test_agendamento_ok_e_horario_ocupado(user, make_client, register):
    r = user.post("/api/appointments", json={"date": future(), "time": "10:00", "service_ids": ["s1", "s7", "s1"]})
    assert r.status_code == 201
    assert r.get_json()["total"] == 75.0  # s1 (50) + s7 (25), duplicado conta uma vez
    outro = make_client()
    register(outro, email="outra@teste.com", phone="81977776666")
    r = outro.post("/api/appointments", json={"date": future(), "time": "10:00", "service_ids": ["s1"]})
    assert r.status_code == 409


def test_indice_unico_impede_reserva_dupla_no_banco(user):
    from psycopg2 import errors
    from database.connection import get_db
    user.post("/api/appointments", json={"date": future(), "time": "11:00", "service_ids": ["s1"]})
    conn = get_db()
    try:
        with conn.cursor() as cur, pytest.raises(errors.UniqueViolation):
            cur.execute("SELECT user_id FROM appointments LIMIT 1")
            uid = cur.fetchone()["user_id"]
            cur.execute("INSERT INTO appointments (id,user_id,date,time,services_json,total) VALUES ('X',%s,%s,'11:00','[]',0)",
                        (uid, future()))
    finally:
        conn.rollback()
        conn.close()


def test_limite_de_agendamentos_por_cliente(app, user):
    app.config["MAX_ACTIVE_APPOINTMENTS_PER_USER"] = 2
    codes = [user.post("/api/appointments", json={"date": future(), "time": t, "service_ids": ["s1"]}).status_code
             for t in ("09:00", "10:00", "11:00")]
    assert codes == [201, 201, 409]


def test_disponibilidade_de_dia_passado_esta_toda_ocupada(client):
    ontem = (datetime.now(ZoneInfo("America/Recife")).date() - timedelta(days=1)).isoformat()
    data = client.get(f"/api/availability?date={ontem}").get_json()
    assert data["occupied"] == data["slots"]
    assert client.get("/api/availability?date=xyz").status_code == 400


# --- Admin ---------------------------------------------------------------------

def test_preco_invalido_e_recusado(admin):
    for p in ("NaN", "Infinity", -5, "abc", True, 10**9):
        assert admin.patch("/api/admin/services/s2", json={"price": p}).status_code == 400, p
    r = admin.patch("/api/admin/services/s2", json={"price": "57.5", "name": "  Novo nome  "})
    assert r.status_code == 200 and r.get_json()["price"] == 57.5 and r.get_json()["name"] == "Novo nome"


def test_edicao_de_preco_sobrevive_ao_reinicio(admin):
    from database.connection import get_db, init_db
    admin.patch("/api/admin/services/s1", json={"price": 99})
    init_db()  # o app roda isso a cada inicialização
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT price FROM services WHERE id = 's1'")
        assert float(cur.fetchone()["price"]) == 99.0
        cur.execute("UPDATE services SET price = 50 WHERE id = 's1'")
    conn.commit()
    conn.close()


def test_reativar_cancelado_com_horario_tomado_da_409(admin, user, make_client, register):
    a = user.post("/api/appointments", json={"date": future(), "time": "15:00", "service_ids": ["s1"]}).get_json()
    assert admin.patch(f"/api/admin/appointments/{a['id']}/status", json={"status": "Cancelado"}).status_code == 200
    outro = make_client()
    register(outro, email="b@teste.com", phone="81911112222")
    assert outro.post("/api/appointments", json={"date": future(), "time": "15:00", "service_ids": ["s1"]}).status_code == 201
    assert admin.patch(f"/api/admin/appointments/{a['id']}/status", json={"status": "Confirmado"}).status_code == 409


def test_cliente_nao_acessa_admin(user):
    assert user.get("/api/admin/dashboard").status_code == 403
