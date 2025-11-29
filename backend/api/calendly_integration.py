from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status

from backend.api.mock_calendly_client import (
    CalendlyIntegrationError,
    get_mock_calendly_client as get_calendly_client,
)
from backend.models.schemas import (
    AppointmentType,
    AvailabilityResponse,
    BookingRequest,
    BookingResponse,
)
from backend.models.settings import AppSettings, get_settings
from backend.tools.data_loader import load_doctor_schedule
from backend.tools.scheduling_utils import combine_datetime, get_duration_minutes, split_name

router = APIRouter(prefix='/api/calendly', tags=['calendly'])


@router.get('/availability', response_model=AvailabilityResponse)
async def get_availability(
    date: str,
    appointment_type: AppointmentType,
    timezone: str,
    settings: AppSettings = Depends(get_settings),
) -> AvailabilityResponse:
    try:
        calendly = get_calendly_client(settings)
        slots = await calendly.get_available_times(appointment_type, date, timezone)
    except CalendlyIntegrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return AvailabilityResponse(date=date, available_slots=slots)


@router.post('/book', response_model=BookingResponse)
async def book_visit(
    payload: BookingRequest,
    settings: AppSettings = Depends(get_settings),
) -> BookingResponse:
    schedule = load_doctor_schedule()
    timezone = schedule.get('timezone', settings.timezone)
    start_dt = combine_datetime(payload.date, payload.start_time, timezone)
    duration_minutes = get_duration_minutes(payload.appointment_type)
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    first_name, last_name = split_name(payload.patient.name)

    try:
        calendly = get_calendly_client(settings)
        booking = await calendly.create_booking(
            appointment_type=payload.appointment_type,
            start_time=start_dt.isoformat(),
            end_time=end_dt.isoformat(),
            invitee={
                'email': payload.patient.email,
                'first_name': first_name,
                'last_name': last_name,
                'timezone': timezone,
            },
            questions=[
                {'question': 'Phone number', 'answer': payload.patient.phone},
                {'question': 'Reason for visit', 'answer': payload.reason},
            ],
            location={'kind': 'phone', 'value': payload.patient.phone},
        )
    except CalendlyIntegrationError as exc:
        raise HTTPException(
            status_code=exc.status_code or status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    resource = booking.get('resource') or booking
    # Mock client provides booking_id and confirmation_code directly
    booking_id = resource.get('booking_id') or resource.get('uri', 'pending').split('/')[-1]
    confirmation_code = resource.get('confirmation_code') or resource.get('name') or resource.get('event_type')
    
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
