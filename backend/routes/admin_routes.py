from datetime import datetime
from flask import Blueprint, jsonify, request
from database.connection import get_db
from backend.models.auth_helpers import admin_required
from backend.services.whatsapp_reminder import run_one_hour_reminders

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
TIME_SLOTS = ["09:00", "10:00", "11:00", "12:00",
              "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"]


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    today_iso = datetime.now().strftime("%Y-%m-%d")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT a.id, a.date, a.time, a.services_json AS services, a.total::float AS total,
                       a.status, a.reminder_sent_at, u.name AS user_name, u.phone AS user_phone, u.email AS user_email
                FROM appointments a JOIN users u ON u.id = a.user_id ORDER BY a.date DESC, a.time DESC
            """)
            appts = cur.fetchall()
            cur.execute("""
                SELECT u.id, u.name, u.phone, u.email,
                       COUNT(a.id) FILTER (WHERE a.status != 'Cancelado') AS appointments_count,
                       COALESCE(SUM(a.total) FILTER (WHERE a.status != 'Cancelado'), 0)::float AS total_spent
                FROM users u LEFT JOIN appointments a ON a.user_id = u.id GROUP BY u.id ORDER BY u.name
            """)
            clients = cur.fetchall()
            cur.execute(
                "SELECT date, time FROM blocked_slots ORDER BY date, time")
            blocks = cur.fetchall()
        active = [a for a in appts if a["status"] != "Cancelado"]
        kpis = {
            "today_count": sum(1 for a in active if a["date"] == today_iso),
            "pending_count": sum(1 for a in appts if a["status"] == "Confirmado"),
            "revenue": sum(float(a["total"]) for a in active),
        }
        return jsonify({"kpis": kpis, "appointments": appts, "clients": clients, "blocks": blocks})
    finally:
        conn.close()


@admin_bp.patch("/appointments/<appt_id>/status")
@admin_required
def update_status(appt_id):
    status = (request.get_json(force=True) or {}).get("status")
    if status not in ("Confirmado", "Concluído", "Cancelado"):
        return jsonify({"error": "Status inválido."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE appointments SET status = %s WHERE id = %s RETURNING id, status", (status, appt_id))
            row = cur.fetchone()
        conn.commit()
        return jsonify(row) if row else (jsonify({"error": "Não encontrado."}), 404)
    finally:
        conn.close()


@admin_bp.patch("/services/<service_id>")
@admin_required
def update_service(service_id):
    data = request.get_json(force=True) or {}
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM services WHERE id = %s", (service_id,))
            cur_row = cur.fetchone()
            if not cur_row:
                return jsonify({"error": "Serviço não encontrado."}), 404
            name = (data.get("name") or cur_row["name"]).strip()
            price = float(data["price"]) if data.get(
                "price") is not None else float(cur_row["price"])
            cur.execute(
                "UPDATE services SET name = %s, price = %s WHERE id = %s RETURNING id, name, price::float AS price, category, active",
                (name, price, service_id),
            )
            updated = cur.fetchone()
        conn.commit()
        return jsonify(updated)
    finally:
        conn.close()


@admin_bp.post("/blocks/toggle")
@admin_required
def toggle_block():
    data = request.get_json(force=True) or {}
    date_str, time_str = (data.get("date") or "").strip(
    ), (data.get("time") or "").strip()
    if not date_str or time_str not in TIME_SLOTS:
        return jsonify({"error": "Data ou horário inválido."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM blocked_slots WHERE date = %s AND time = %s", (date_str, time_str))
            row = cur.fetchone()
            if row:
                cur.execute(
                    "DELETE FROM blocked_slots WHERE id = %s", (row["id"],))
                blocked = False
            else:
                cur.execute(
                    "INSERT INTO blocked_slots (date, time) VALUES (%s,%s)", (date_str, time_str))
                blocked = True
        conn.commit()
        return jsonify({"date": date_str, "time": time_str, "blocked": blocked})
    finally:
        conn.close()


@admin_bp.post("/reminders/run")
@admin_required
def run_reminders():
    return jsonify(run_one_hour_reminders())
