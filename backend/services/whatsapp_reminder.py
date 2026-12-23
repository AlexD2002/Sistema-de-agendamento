import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from database.connection import get_db
from backend.models.auth_helpers import only_digits
from backend.services.schedule import now_local, studio_tz


def send_whatsapp_cloud_api(to_phone: str, message: str) -> bool:
    token = os.environ.get("WABA_TOKEN")
    phone_id = os.environ.get("WABA_PHONE_ID")
    if not token or not phone_id:
        return False

    digits_phone = only_digits(to_phone)
    if not digits_phone.startswith("55"):
        digits_phone = "55" + digits_phone

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    payload = {"messaging_product": "whatsapp", "to": digits_phone,
               "type": "text", "text": {"body": message}}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except urllib.error.URLError:
        return False


def run_one_hour_reminders() -> dict:
    now = now_local()  # fuso do estúdio; datetime.now() no servidor UTC nunca caía na janela
    conn = get_db()
    sent_ids, eligible = [], []
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT a.id, a.date, a.time, a.services_json, u.name, u.phone
                FROM appointments a JOIN users u ON u.id = a.user_id
                WHERE a.status = 'Confirmado' AND a.reminder_sent_at IS NULL
            """)
            rows = cur.fetchall()
            for r in rows:
                try:
                    dt = datetime.strptime(
                        f"{r['date']} {r['time']}", "%Y-%m-%d %H:%M").replace(tzinfo=studio_tz())
                except ValueError:
                    continue
                diff_min = (dt - now).total_seconds() / 60.0
                if 45 <= diff_min <= 75:
                    services_txt = ", ".join(s["name"]
                                             for s in (r["services_json"] or []))
                    msg = f"Olá {r['name'].split()[0]}! Lembrete do STUDIO VITAL: seu horário de {services_txt} é hoje às {r['time']}."
                    ok = send_whatsapp_cloud_api(r["phone"], msg)
                    if ok:
                        cur.execute(
                            "UPDATE appointments SET reminder_sent_at = NOW() WHERE id = %s", (r["id"],))
                        sent_ids.append(r["id"])
                    eligible.append(
                        {"id": r["id"], "name": r["name"], "time": r["time"], "sent": ok})
        conn.commit()
        return {"checked": len(rows), "eligible": eligible, "sent_ids": sent_ids}
    finally:
        conn.close()
