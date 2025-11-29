from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from backend.api.mock_calendly_client import CalendlyIntegrationError, get_mock_calendly_client as get_calendly_client
from backend.models.schemas import AppointmentType, TimeSlot
from backend.models.settings import AppSettings

TIME_BUCKETS = {
    'morning': (6, 12),
    'afternoon': (12, 17),
    'evening': (17, 21),
}


@dataclass
class AvailabilityPreferences:
    appointment_type: AppointmentType
    target_date: date
    timezone: str
    time_of_day: Optional[str] = None
    flexibility_days: int = 3


def _parse_iso(value: str) -> datetime:
    if value.endswith('Z'):
        value = value.replace('Z', '+00:00')
    return datetime.fromisoformat(value)


def _slot_in_bucket(slot: TimeSlot, bucket: Optional[str], timezone: str) -> bool:
    if not bucket or bucket not in TIME_BUCKETS:
        return True
    start_dt = _parse_iso(slot.start_time)
    zone = ZoneInfo(timezone)
    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=zone)
    start_hour = start_dt.astimezone(zone).hour
    start, end = TIME_BUCKETS[bucket]
    return start <= start_hour < end


async def find_best_slots(
    preferences: AvailabilityPreferences, settings: AppSettings
) -> tuple[str, list[TimeSlot]]:
    calendly = get_calendly_client(settings)
    target_date = preferences.target_date

    for offset in range(preferences.flexibility_days + 1):
        query_date = target_date + timedelta(days=offset)
        date_str = query_date.isoformat()
        try:
            slots = await calendly.get_available_times(
                preferences.appointment_type, date_str, preferences.timezone
            )
        except CalendlyIntegrationError:
            raise
        filtered = [
            slot
            for slot in slots
            if slot.available and _slot_in_bucket(slot, preferences.time_of_day, preferences.timezone)
        ]
        if filtered:
            return date_str, filtered[:5]
    return target_date.isoformat(), []
