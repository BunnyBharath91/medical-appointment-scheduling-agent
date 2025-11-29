"""
Mock Calendly API Client

This is a simplified mock implementation that behaves like Calendly's API
for the purpose of the assignment. It generates available time slots based
on the doctor's schedule and tracks bookings in memory.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.models.schemas import AppointmentType, TimeSlot
from backend.models.settings import AppSettings
from backend.tools.data_loader import load_doctor_schedule
from backend.tools.scheduling_utils import get_duration_minutes

logger = logging.getLogger(__name__)

# In-memory storage for bookings (in production, this would be a database)
_bookings: dict[str, dict[str, Any]] = {}
_booking_counter = 0


class CalendlyIntegrationError(RuntimeError):
    """Error raised when Calendly operations fail."""

    def __init__(self, message: str, status_code: int | None = None, details: Any | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.details = details


@dataclass
class MockCalendlyClient:
    """Mock Calendly client that simulates Calendly API behavior."""

    def _get_working_hours(self, target_date: date) -> tuple[str, str] | None:
        """Get working hours for a given date."""
        schedule = load_doctor_schedule()
        working_hours = schedule.get('working_hours', {})
        
        weekday = target_date.strftime('%A').lower()
        day_schedule = working_hours.get(weekday)
        
        if not day_schedule:
            return None
        
        return day_schedule.get('start'), day_schedule.get('end')

    def _generate_time_slots(
        self,
        target_date: date,
        appointment_type: AppointmentType,
        timezone: str,
    ) -> list[TimeSlot]:
        """Generate available time slots for a given date and appointment type."""
        working_hours = self._get_working_hours(target_date)
        if not working_hours:
            return []  # Clinic is closed on this day
        
        start_hour_str, end_hour_str = working_hours
        duration_minutes = get_duration_minutes(appointment_type)
        
        # Parse working hours
        start_hour, start_min = map(int, start_hour_str.split(':'))
        end_hour, end_min = map(int, end_hour_str.split(':'))
        
        # Create datetime objects
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(timezone)
        except Exception:
            tz = None
        
        base_datetime = datetime.combine(target_date, datetime.min.time().replace(hour=start_hour, minute=start_min))
        if tz:
            base_datetime = base_datetime.replace(tzinfo=tz)
        
        end_datetime = datetime.combine(target_date, datetime.min.time().replace(hour=end_hour, minute=end_min))
        if tz:
            end_datetime = end_datetime.replace(tzinfo=tz)
        
        slots: list[TimeSlot] = []
        current_time = base_datetime
        
        # Generate 30-minute interval slots (can be adjusted)
        slot_interval = timedelta(minutes=30)
        
        while current_time + timedelta(minutes=duration_minutes) <= end_datetime:
            slot_end = current_time + timedelta(minutes=duration_minutes)
            
            # Check if this slot conflicts with existing bookings
            is_available = self._is_slot_available(current_time, slot_end)
            
            slots.append(
                TimeSlot(
                    start_time=current_time.isoformat(),
                    end_time=slot_end.isoformat(),
                    available=is_available,
                    source='internal',  # Mark as internal/mock
                )
            )
            
            current_time += slot_interval
        
        return slots

    def _is_slot_available(self, start_time: datetime, end_time: datetime) -> bool:
        """Check if a time slot is available (not already booked)."""
        for booking in _bookings.values():
            booking_start = datetime.fromisoformat(booking['start_time'])
            booking_end = datetime.fromisoformat(booking['end_time'])
            
            # Check for overlap
            if not (end_time <= booking_start or start_time >= booking_end):
                return False  # Slot is booked
        
        return True  # Slot is available

    async def get_available_times(
        self,
        appointment_type: AppointmentType,
        date_str: str,
        timezone: str,
    ) -> list[TimeSlot]:
        """
        Get available time slots for a given date and appointment type.
        
        This mimics Calendly's GET /event_types/{uuid}/available_times endpoint.
        """
        try:
            target_date = datetime.fromisoformat(date_str.split('T')[0]).date()
        except (ValueError, AttributeError):
            target_date = date.fromisoformat(date_str)
        
        slots = self._generate_time_slots(target_date, appointment_type, timezone)
        
        # Filter to only show available slots
        available_slots = [slot for slot in slots if slot.available]
        
        logger.info(
            f'Generated {len(available_slots)} available slots for {appointment_type.value} on {date_str}'
        )
        
        return available_slots

    async def create_booking(
        self,
        appointment_type: AppointmentType,
        start_time: str,
        end_time: str,
        invitee: dict[str, Any],
        questions: list[dict[str, str]] | None = None,
        location: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Create a booking (mock implementation).
        
        This mimics Calendly's booking creation but stores bookings locally.
        """
        global _booking_counter
        
        # Parse times
        try:
            start_dt = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(end_time.replace('Z', '+00:00'))
        except ValueError:
            start_dt = datetime.fromisoformat(start_time)
            end_dt = datetime.fromisoformat(end_time)
        
        # Check if slot is still available
        if not self._is_slot_available(start_dt, end_dt):
            raise CalendlyIntegrationError(
                'This time slot is no longer available. Please select another time.',
                status_code=409,
            )
        
        # Generate booking ID and confirmation code
        _booking_counter += 1
        booking_id = f'APPT-{datetime.now().year}-{_booking_counter:04d}'
        confirmation_code = f'CONF-{uuid.uuid4().hex[:8].upper()}'
        
        # Store booking
        booking_data = {
            'booking_id': booking_id,
            'confirmation_code': confirmation_code,
            'appointment_type': appointment_type.value,
            'start_time': start_dt.isoformat(),
            'end_time': end_dt.isoformat(),
            'invitee': invitee,
            'questions': questions or [],
            'location': location,
            'created_at': datetime.now().isoformat(),
        }
        
        _bookings[booking_id] = booking_data
        
        logger.info(f'Created booking {booking_id} for {invitee.get("email", "unknown")}')
        
        # Return response in Calendly-like format
        return {
            'resource': {
                'uri': f'mock://scheduled_events/{booking_id}',
                'name': f'{appointment_type.value.title()} Appointment',
                'event_type': f'mock://event_types/{appointment_type.value}',
                'start_time': start_dt.isoformat(),
                'end_time': end_dt.isoformat(),
                'invitees': [invitee],
                'booking_id': booking_id,
                'confirmation_code': confirmation_code,
            }
        }

    async def list_event_types(self) -> list[dict[str, Any]]:
        """List available event types (mock implementation)."""
        schedule = load_doctor_schedule()
        appointment_types = schedule.get('appointment_types', {})
        
        event_types = []
        for apt_type, duration in appointment_types.items():
            event_types.append({
                'uri': f'mock://event_types/{apt_type}',
                'name': f'{apt_type.title()} ({duration} min)',
                'slug': apt_type,
                'duration': duration,
            })
        
        return event_types


# Global cache for client instances
_client_cache: dict[tuple, MockCalendlyClient] = {}


def get_mock_calendly_client(settings: AppSettings | None = None) -> MockCalendlyClient:
    """Get or create a mock Calendly client instance."""
    # Mock client doesn't need credentials, but we cache by settings for consistency
    cache_key = ('mock',)
    if cache_key not in _client_cache:
        _client_cache[cache_key] = MockCalendlyClient()
    return _client_cache[cache_key]

