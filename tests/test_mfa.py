import time

import pyotp

from conftest import ADMIN


def setup_and_enable(c):
    r = c.post("/api/auth/mfa/setup", json={})
    assert r.status_code == 200, r.get_json()
    data = r.get_json()
    assert data["qr_svg"].startswith("data:image/svg+xml;base64,")
    assert data["otpauth_uri"].startswith("otpauth://totp/")
    totp = pyotp.TOTP(data["secret"])
    r = c.post("/api/auth/mfa/enable", json={"code": totp.now()})
    assert r.status_code == 200, r.get_json()
    return totp


def previous_code(totp):
    return totp.at(time.time(), counter_offset=-1)


def login(c, password="senha-forte-1"):
    return c.post("/api/auth/login", json={"identifier": "cliente@teste.com", "password": password})


def test_cliente_ativa_2fa_e_login_passa_a_exigir_codigo(user, make_client):
    totp = setup_and_enable(user)
    assert user.get("/api/auth/session").get_json()["mfa_enabled"] is True

    c = make_client()
    r = login(c)
    assert r.status_code == 200 and r.get_json() == {"mfa_required": True, "role": "client"}
    # Senha certa sem o código NÃO dá acesso
    assert c.get("/api/appointments").status_code == 401
    assert c.get("/api/auth/session").get_json()["role"] is None

    assert c.post("/api/auth/mfa/verify", json={"code": "000000"}).status_code == 401
    # O código usado para ativar não serve de novo (anti-replay); usa o próximo intervalo
    code = totp.at(time.time(), counter_offset=1)
    r = c.post("/api/auth/mfa/verify", json={"code": code})
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["role"] == "client"
    assert c.get("/api/appointments").status_code == 200


def test_codigo_nao_pode_ser_reutilizado(user, make_client):
    totp = setup_and_enable(user)
    code = totp.at(time.time(), counter_offset=1)
    c1, c2 = make_client(), make_client()
    login(c1), login(c2)
    assert c1.post("/api/auth/mfa/verify", json={"code": code}).status_code == 200
    r = c2.post("/api/auth/mfa/verify", json={"code": code})
    assert r.status_code == 401 and "já foi usado" in r.get_json()["error"]
    # código mais antigo que o último usado também é recusado
    assert c2.post("/api/auth/mfa/verify", json={"code": previous_code(totp)}).status_code == 401


def test_bloqueio_apos_5_codigos_errados(user, make_client):
    totp = setup_and_enable(user)
    c = make_client()
    login(c)
    for _ in range(5):
        c.post("/api/auth/mfa/verify", json={"code": "123456"})
    r = c.post("/api/auth/mfa/verify", json={"code": totp.at(time.time(), counter_offset=1)})
    assert r.status_code == 401 and "Muitas tentativas" in r.get_json()["error"]


def test_verificacao_pendente_expira(app, user, make_client):
    setup_and_enable(user)
    c = make_client()
    login(c)
    with c.session_transaction() as s:
        s["mfa_pending"]["exp"] = 0
        s.modified = True
    assert c.post("/api/auth/mfa/verify", json={"code": "123456"}).status_code == 401


def test_desativar_exige_codigo_valido(user):
    totp = setup_and_enable(user)
    assert user.post("/api/auth/mfa/disable", json={"code": "111111"}).status_code == 400
    assert user.post("/api/auth/mfa/disable", json={"code": totp.at(time.time(), counter_offset=1)}).status_code == 200
    assert user.get("/api/auth/session").get_json()["mfa_enabled"] is False


def test_nao_regera_segredo_com_2fa_ativa(user):
    setup_and_enable(user)
    assert user.post("/api/auth/mfa/setup", json={}).status_code == 409


def test_ativar_com_codigo_errado_falha(user):
    user.post("/api/auth/mfa/setup", json={})
    assert user.post("/api/auth/mfa/enable", json={"code": "abc"}).status_code == 400
    assert user.get("/api/auth/session").get_json()["mfa_enabled"] is False


def test_admin_com_2fa(admin, make_client):
    totp = setup_and_enable(admin)
    c = make_client()
    r = c.post("/api/auth/admin-login", json=ADMIN)
    assert r.get_json()["mfa_required"] is True
    assert c.get("/api/admin/dashboard").status_code == 403
    r = c.post("/api/auth/mfa/verify", json={"code": totp.at(time.time(), counter_offset=1)})
    assert r.status_code == 200 and r.get_json()["role"] == "admin"
    assert c.get("/api/admin/dashboard").get_json()["admin_mfa_enabled"] is True


def test_admin_reseta_2fa_do_cliente(admin, user, make_client):
    setup_and_enable(user)
    clients = admin.get("/api/admin/dashboard").get_json()["clients"]
    assert clients[0]["mfa_enabled"] is True
    assert admin.post(f"/api/admin/users/{clients[0]['id']}/mfa/reset", json={}).get_json()["reset"] is True
    r = login(make_client())
    assert r.get_json()["role"] == "client" and "mfa_required" not in r.get_json()


def test_cli_reset_mfa_admin(app, admin):
    setup_and_enable(admin)
    result = app.test_cli_runner().invoke(args=["reset-mfa", "admin"])
    assert "2FA removida" in result.output
