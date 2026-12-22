import json
import uuid
from flask import Blueprint, jsonify, request, session
from database.connection import get_db
from backend.models.auth_helpers import login_required

booking_bp = Blueprint("booking", __name__, url_prefix="/api")
TIME_SLOTS = ["09:00", "10:00", "11:00", "12:00",
              "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"]


@booking_bp.get("/services")
def list_services():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, price::float AS price, category, active FROM services ORDER BY id")
            return jsonify(cur.fetchall())
    finally:
        conn.close()


@booking_bp.get("/availability")
def availability():
    date_str = (request.args.get("date") or "").strip()
    if not date_str:
        return jsonify({"error": "Data obrigatória."}), 400
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT time FROM appointments WHERE date = %s AND status != 'Cancelado'", (date_str,))
            booked = [r["time"] for r in cur.fetchall()]
            cur.execute(
                "SELECT time FROM blocked_slots WHERE date = %s", (date_str,))
            blocked = [r["time"] for r in cur.fetchall()]
        return jsonify({"date": date_str, "slots": TIME_SLOTS, "occupied": sorted(set(booked + blocked))})
    finally:
        conn.close()


@booking_bp.get("/appointments")
@login_required
def my_appointments():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, date, time, services_json AS services, total::float AS total, status FROM appointments WHERE user_id = %s ORDER BY date DESC, time DESC",
                (session["user_id"],),
            )
            return jsonify(cur.fetchall())
    finally:
        conn.close()


@booking_bp.post("/appointments")
@login_required
def create_appointment():
    data = request.get_json(force=True) or {}
    date_str = (data.get("date") or "").strip()
    time_str = (data.get("time") or "").strip()
    service_ids = data.get("service_ids") or []
    if not date_str or time_str not in TIME_SLOTS or not service_ids:
        return jsonify({"error": "Dados inválidos."}), 400

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM appointments WHERE date = %s AND time = %s AND status != 'Cancelado'", (date_str, time_str))
            if cur.fetchone():
                return jsonify({"error": "Horário ocupado."}), 409
            cur.execute(
                "SELECT 1 FROM blocked_slots WHERE date = %s AND time = %s", (date_str, time_str))
            if cur.fetchone():
                return jsonify({"error": "Horário bloqueado."}), 409
            cur.execute(
                "SELECT id, name, price::float AS price FROM services WHERE id = ANY(%s) AND active = TRUE", (service_ids,))
            chosen = cur.fetchall()
            if not chosen:
                return jsonify({"error": "Serviços inválidos."}), 400
            total = sum(float(s["price"]) for s in chosen)
            appt_id = f"AB-{uuid.uuid4().hex[:6].upper()}"
            cur.execute(
                "INSERT INTO appointments (id, user_id, date, time, services_json, total, status) VALUES (%s,%s,%s,%s,%s::jsonb,%s,'Confirmado') RETURNING id, date, time, services_json AS services, total::float AS total, status",
                (appt_id, session["user_id"], date_str,
                 time_str, json.dumps(chosen), total),
            )
            created = cur.fetchone()
        conn.commit()
        return jsonify(created), 201
    finally:
        conn.close()
