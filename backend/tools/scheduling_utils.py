from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from backend.models.schemas import AppointmentType
from backend.tools.data_loader import load_doctor_schedule


def get_duration_minutes(appointment_type: AppointmentType) -> int:
    schedule = load_doctor_schedule()
    durations = schedule.get('appointment_types', {})
    return int(durations.get(appointment_type.value, 30))


def combine_datetime(date_str: str, time_str: str, timezone_str: str) -> datetime:
    if 'T' in time_str:
        dt = datetime.fromisoformat(time_str)
    else:
        dt = datetime.fromisoformat(f'{date_str}T{time_str}')
    try:
        tz = ZoneInfo(timezone_str)
    except Exception:  # pragma: no cover - fallback
        tz = ZoneInfo('UTC')
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt


def split_name(full_name: str) -> tuple[str, str]:
    parts = [part for part in full_name.strip().split(' ') if part]
    if not parts:
        return '', ''
    first = parts[0]
    last = ' '.join(parts[1:]) if len(parts) > 1 else first
    return first, last
