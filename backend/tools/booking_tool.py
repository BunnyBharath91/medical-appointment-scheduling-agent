from __future__ import annotations

from datetime import timedelta

from backend.api.mock_calendly_client import CalendlyIntegrationError, get_mock_calendly_client as get_calendly_client
from backend.models.schemas import AppointmentBooking, BookingResponse
from backend.models.settings import AppSettings
from backend.tools.data_loader import load_doctor_schedule
from backend.tools.scheduling_utils import combine_datetime, get_duration_minutes, split_name


async def submit_booking(booking: AppointmentBooking, settings: AppSettings) -> BookingResponse:
    schedule = load_doctor_schedule()
    timezone = schedule.get('timezone', settings.timezone)
    start_dt = combine_datetime(booking.date, booking.start_time, timezone)
    duration_minutes = get_duration_minutes(booking.appointment_type)
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    first_name, last_name = split_name(booking.patient.name)

    calendly = get_calendly_client(settings)
    result = await calendly.create_booking(
        appointment_type=booking.appointment_type,
        start_time=start_dt.isoformat(),
        end_time=end_dt.isoformat(),
        invitee={
            'email': booking.patient.email,
            'first_name': first_name,
            'last_name': last_name,
            'timezone': timezone,
        },
        questions=[
            {'question': 'Phone number', 'answer': booking.patient.phone},
            {'question': 'Reason for visit', 'answer': booking.reason},
        ],
        location={'kind': 'phone', 'value': booking.patient.phone},
    )

    resource = result.get('resource') or result
    # Mock client provides booking_id and confirmation_code directly
    booking_id = resource.get('booking_id') or resource.get('uri', 'pending').split('/')[-1]
    confirmation_code = resource.get('confirmation_code') or resource.get('event_type') or resource.get('name')
    
    details = {
        'start_time': start_dt.isoformat(),
        'end_time': end_dt.isoformat(),
        'timezone': timezone,
    }
    
    return BookingResponse(
        booking_id=booking_id,
        status='confirmed',
        confirmation_code=confirmation_code,
        details=details,
    )
