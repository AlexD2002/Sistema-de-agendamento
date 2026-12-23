import math

from flask import Blueprint, jsonify
from psycopg2 import errors as pg_errors

from backend.models.auth_helpers import admin_required, get_str, json_body
from backend.services import mfa
from backend.services.schedule import TIME_SLOTS, parse_iso_date, today_local
from backend.services.whatsapp_reminder import run_one_hour_reminders
from database.connection import get_db

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
MAX_PRICE = 100_000


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    today_iso = today_local().isoformat()  # fuso do estúdio, não o do servidor (UTC na nuvem)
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
                       COALESCE(SUM(a.total) FILTER (WHERE a.status != 'Cancelado'), 0)::float AS total_spent,
                       EXISTS (SELECT 1 FROM mfa_totp m WHERE m.principal = 'user:' || u.id AND m.enabled) AS mfa_enabled
                FROM users u LEFT JOIN appointments a ON a.user_id = u.id GROUP BY u.id ORDER BY u.name
            """)
            clients = cur.fetchall()
            cur.execute("SELECT date, time FROM blocked_slots ORDER BY date, time")
            blocks = cur.fetchall()
            admin_mfa = mfa.is_enabled(cur, mfa.admin_principal())
        active = [a for a in appts if a["status"] != "Cancelado"]
        kpis = {
            "today_count": sum(1 for a in active if a["date"] == today_iso),
            "pending_count": sum(1 for a in appts if a["status"] == "Confirmado"),
            "revenue": sum(float(a["total"]) for a in active),
        }
        return jsonify({"kpis": kpis, "appointments": appts, "clients": clients,
                        "blocks": blocks, "admin_mfa_enabled": admin_mfa})
    finally:
        conn.close()


@admin_bp.patch("/appointments/<appt_id>/status")
@admin_required
def update_status(appt_id):
    status = json_body().get("status")
    if status not in ("Confirmado", "Concluído", "Cancelado"):
        return jsonify({"error": "Status inválido."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    "UPDATE appointments SET status = %s WHERE id = %s RETURNING id, status", (status, appt_id))
            except pg_errors.UniqueViolation:
                conn.rollback()
                return jsonify({"error": "Não dá para reativar: o horário já foi ocupado por outro agendamento."}), 409
            row = cur.fetchone()
        conn.commit()
        return jsonify(row) if row else (jsonify({"error": "Não encontrado."}), 404)
    finally:
        conn.close()


@admin_bp.patch("/services/<service_id>")
@admin_required
def update_service(service_id):
    data = json_body()
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM services WHERE id = %s", (service_id,))
            cur_row = cur.fetchone()
            if not cur_row:
                return jsonify({"error": "Serviço não encontrado."}), 404
            name = get_str(data, "name", 120)
            if name is None:
                return jsonify({"error": "Nome inválido."}), 400
            name = name or cur_row["name"]
            if len(name) < 2:
                return jsonify({"error": "Nome muito curto."}), 400
            raw_price = data.get("price")
            if raw_price is None:
                price = float(cur_row["price"])
            else:
                if isinstance(raw_price, bool) or not isinstance(raw_price, (int, float, str)):
                    return jsonify({"error": "Preço inválido."}), 400
                try:
                    price = float(raw_price)
                except ValueError:
                    return jsonify({"error": "Preço inválido."}), 400
                # Antes aceitava "NaN", negativos e infinito (NaN contaminava todos os totais).
                if not math.isfinite(price) or price < 0 or price > MAX_PRICE:
                    return jsonify({"error": f"Preço deve estar entre 0 e {MAX_PRICE}."}), 400
            cur.execute(
                "UPDATE services SET name = %s, price = %s WHERE id = %s RETURNING id, name, price::float AS price, category, active",
                (name, round(price, 2), service_id),
            )
            updated = cur.fetchone()
        conn.commit()
        return jsonify(updated)
    finally:
        conn.close()


@admin_bp.post("/blocks/toggle")
@admin_required
def toggle_block():
    data = json_body()
    d = parse_iso_date(data.get("date"))
    time_str = data.get("time")
    if d is None or time_str not in TIME_SLOTS:
        return jsonify({"error": "Data ou horário inválido."}), 400
    date_str = d.isoformat()
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM blocked_slots WHERE date = %s AND time = %s RETURNING id", (date_str, time_str))
            blocked = False
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO blocked_slots (date, time) VALUES (%s,%s) ON CONFLICT (date, time) DO NOTHING",
                    (date_str, time_str))
                blocked = True
        conn.commit()
        return jsonify({"date": date_str, "time": time_str, "blocked": blocked})
    finally:
        conn.close()


@admin_bp.post("/users/<user_id>/mfa/reset")
@admin_required
def reset_user_mfa(user_id):
    """Para cliente que perdeu o celular: remove a 2FA e ela pode ativar de novo."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            removed = mfa.reset(cur, mfa.user_principal(user_id))
        conn.commit()
        return jsonify({"reset": removed})
    finally:
        conn.close()


@admin_bp.post("/reminders/run")
@admin_required
def run_reminders():
    return jsonify(run_one_hour_reminders())
