from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class AppointmentType(str, Enum):
    consultation = 'consultation'
    followup = 'followup'
    physical = 'physical'
    specialist = 'specialist'


class TimeSlot(BaseModel):
    start_time: str
    end_time: str
    available: bool = True
    source: Literal['calendly', 'internal'] = 'calendly'


class PatientInfo(BaseModel):
    name: str
    email: EmailStr
    phone: str
    reason_for_visit: str
    is_first_visit: bool = True


class AppointmentRequest(BaseModel):
    appointment_type: AppointmentType
    date: str
    time_preference: Optional[str] = None
    date_flexibility: Optional[str] = None
    timezone: str
    notes: Optional[str] = None


class AppointmentBooking(BaseModel):
    appointment_type: AppointmentType
    date: str
    start_time: str
    patient: PatientInfo
    reason: str


class ChatMessage(BaseModel):
    conversation_id: str
    role: Literal['user', 'assistant', 'system']
    content: str
    metadata: dict | None = None


class AssistantMessage(BaseModel):
    role: Literal['assistant'] = 'assistant'
    content: str
    suggestions: list[str] | None = None


class AppointmentConfirmation(BaseModel):
    booking_id: str
    status: Literal['pending', 'confirmed', 'failed'] = 'pending'
    confirmation_code: str | None = None
    details: dict | None = None


class ChatResponse(BaseModel):
    messages: list[AssistantMessage]
    state: dict = Field(default_factory=dict)
    appointment_confirmation: AppointmentConfirmation | None = None


class AvailabilityQuery(BaseModel):
    date: str
    appointment_type: AppointmentType
    timezone: str


class AvailabilityResponse(BaseModel):
    date: str
    available_slots: list[TimeSlot]


class BookingRequest(BaseModel):
    appointment_type: AppointmentType
    date: str
    start_time: str
    patient: PatientInfo
    reason: str


class BookingResponse(BaseModel):
    booking_id: str
    status: Literal['confirmed', 'failed']
    confirmation_code: str | None = None
    details: dict | None = None


class APIError(BaseModel):
    code: str
    message: str
    details: dict | None = None
