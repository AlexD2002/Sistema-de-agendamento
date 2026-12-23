import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def test_lembrete_funciona_com_servidor_em_utc(app, user, monkeypatch):
    """Antes usava datetime.now() do servidor: na nuvem (UTC) o horário nunca caía na janela de 1h."""
    from backend.services import whatsapp_reminder
    from database.connection import get_db

    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    sent = []
    monkeypatch.setattr(whatsapp_reminder, "send_whatsapp_cloud_api", lambda phone, msg: sent.append(msg) or True)

    em_1h = datetime.now(ZoneInfo("America/Recife")) + timedelta(minutes=60)
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users LIMIT 1")
        uid = cur.fetchone()["id"]
        cur.execute(
            "INSERT INTO appointments (id,user_id,date,time,services_json,total) VALUES ('R1',%s,%s,%s,'[{\"name\":\"Buço\"}]',25)",
            (uid, em_1h.date().isoformat(), em_1h.strftime("%H:%M")),
        )
    conn.commit()
    conn.close()
    try:
        with app.app_context():
            result = whatsapp_reminder.run_one_hour_reminders()
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()
    assert result["sent_ids"] == ["R1"], result
    assert "Buço" in sent[0]
