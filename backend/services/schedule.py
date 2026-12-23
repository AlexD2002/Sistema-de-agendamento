"""Regras de agenda compartilhadas (horários, fuso do estúdio e validação de datas)."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from flask import current_app

TIME_SLOTS = ["09:00", "10:00", "11:00", "12:00",
              "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"]


def studio_tz() -> ZoneInfo:
    return ZoneInfo(current_app.config.get("STUDIO_TZ", "America/Recife"))


def now_local() -> datetime:
    """Hora atual no fuso do estúdio (servidores na nuvem rodam em UTC)."""
    return datetime.now(studio_tz())


def today_local() -> date:
    return now_local().date()


def parse_iso_date(value) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def slot_datetime(d: date, slot: str) -> datetime:
    return datetime.combine(d, time.fromisoformat(slot), tzinfo=studio_tz())


def past_slots(d: date) -> list[str]:
    """Horários do dia que já passaram (todos, se o dia já passou)."""
    now = now_local()
    return [s for s in TIME_SLOTS if slot_datetime(d, s) <= now]


def validate_booking_date(date_str) -> tuple[date | None, str | None]:
    d = parse_iso_date(date_str)
    if d is None:
        return None, "Data inválida."
    today = today_local()
    if d < today:
        return None, "Não é possível agendar em uma data passada."
    max_days = current_app.config.get("BOOKING_MAX_DAYS_AHEAD", 120)
    if d > today + timedelta(days=max_days):
        return None, f"Agendamentos só podem ser feitos com até {max_days} dias de antecedência."
    return d, None
