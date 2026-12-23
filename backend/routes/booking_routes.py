import json
import uuid

from flask import Blueprint, current_app, jsonify, request, session
from psycopg2 import errors as pg_errors

from backend.extensions import limiter
from backend.models.auth_helpers import json_body, login_required
from backend.services.schedule import (
    TIME_SLOTS, parse_iso_date, past_slots, today_local, validate_booking_date,
)
from database.connection import get_db

booking_bp = Blueprint("booking", __name__, url_prefix="/api")
MAX_SERVICES_PER_BOOKING = 10


@booking_bp.get("/services")
def list_services():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, price::float AS price, category, active FROM services ORDER BY length(id), id")
            return jsonify(cur.fetchall())
    finally:
        conn.close()


@booking_bp.get("/availability")
def availability():
    d = parse_iso_date(request.args.get("date"))
    if d is None:
        return jsonify({"error": "Data inválida."}), 400
    date_str = d.isoformat()
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT time FROM appointments WHERE date = %s AND status != 'Cancelado'", (date_str,))
            booked = [r["time"] for r in cur.fetchall()]
            cur.execute("SELECT time FROM blocked_slots WHERE date = %s", (date_str,))
            blocked = [r["time"] for r in cur.fetchall()]
        # Horários que já passaram (no fuso do estúdio) também aparecem como indisponíveis.
        occupied = set(booked + blocked + past_slots(d))
        return jsonify({"date": date_str, "slots": TIME_SLOTS, "occupied": sorted(occupied)})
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


def _parse_service_ids(raw):
    if not isinstance(raw, list) or not raw or len(raw) > MAX_SERVICES_PER_BOOKING:
        return None
    ids = []
    for item in raw:
        if not isinstance(item, str) or not item or len(item) > 40:
            return None
        if item not in ids:
            ids.append(item)
    return ids


@booking_bp.post("/appointments")
@login_required
@limiter.limit("20 per hour")
def create_appointment():
    data = json_body()
    d, err = validate_booking_date(data.get("date"))
    if err:
        return jsonify({"error": err}), 400
    time_str = data.get("time")
    if time_str not in TIME_SLOTS:
        return jsonify({"error": "Horário inválido."}), 400
    if time_str in past_slots(d):
        return jsonify({"error": "Esse horário já passou."}), 400
    service_ids = _parse_service_ids(data.get("service_ids"))
    if not service_ids:
        return jsonify({"error": "Selecione ao menos um serviço válido."}), 400
    date_str = d.isoformat()

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE id = %s", (session["user_id"],))
            if not cur.fetchone():
                session.clear()
                return jsonify({"error": "Sessão inválida. Entre novamente."}), 401

            # Evita que uma única conta reserve a agenda inteira.
            limit = current_app.config.get("MAX_ACTIVE_APPOINTMENTS_PER_USER", 5)
            cur.execute(
                "SELECT COUNT(*) AS n FROM appointments WHERE user_id = %s AND status = 'Confirmado' AND date >= %s",
                (session["user_id"], today_local().isoformat()),
            )
            if limit and cur.fetchone()["n"] >= limit:
                return jsonify({"error": f"Você já tem {limit} agendamentos em aberto. Fale com o estúdio para marcar mais."}), 409

            cur.execute(
                "SELECT 1 FROM appointments WHERE date = %s AND time = %s AND status != 'Cancelado'", (date_str, time_str))
            if cur.fetchone():
                return jsonify({"error": "Horário ocupado."}), 409
            cur.execute(
                "SELECT 1 FROM blocked_slots WHERE date = %s AND time = %s", (date_str, time_str))
            if cur.fetchone():
                return jsonify({"error": "Horário bloqueado."}), 409
            cur.execute(
                "SELECT id, name, price::float AS price FROM services WHERE id = ANY(%s) AND active = TRUE ORDER BY array_position(%s::text[], id)",
                (service_ids, service_ids),
            )
            chosen = cur.fetchall()
            if len(chosen) != len(service_ids):
                return jsonify({"error": "Algum serviço escolhido não está mais disponível."}), 400
            total = round(sum(float(s["price"]) for s in chosen), 2)
            appt_id = f"AB-{uuid.uuid4().hex[:8].upper()}"
            try:
                cur.execute(
                    "INSERT INTO appointments (id, user_id, date, time, services_json, total, status) VALUES (%s,%s,%s,%s,%s::jsonb,%s,'Confirmado') RETURNING id, date, time, services_json AS services, total::float AS total, status",
                    (appt_id, session["user_id"], date_str, time_str, json.dumps(chosen), total),
                )
            except pg_errors.UniqueViolation:
                # Duas pessoas tentaram o mesmo horário ao mesmo tempo: o índice único do banco segura.
                conn.rollback()
                return jsonify({"error": "Horário ocupado."}), 409
            created = cur.fetchone()
        conn.commit()
        return jsonify(created), 201
    finally:
        conn.close()
