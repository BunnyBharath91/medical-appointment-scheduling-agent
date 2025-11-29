from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from dateutil import parser as date_parser
from fastapi.logger import logger

from backend.agent.llm_client import LLMClient
from backend.agent.prompts import BASE_SYSTEM_PROMPT, build_conversation_messages, build_polish_messages
from backend.models.schemas import (
    AppointmentBooking,
    AppointmentConfirmation,
    AppointmentType,
    AssistantMessage,
    ChatMessage,
    ChatResponse,
    PatientInfo,
    TimeSlot,
)
from backend.models.settings import AppSettings, get_settings
from backend.rag.faq_rag import FAQRAGPipeline
from backend.tools.availability_tool import AvailabilityPreferences, find_best_slots
from backend.tools.booking_tool import submit_booking

FAQ_KEYWORDS = [
    'insurance',
    'bill',
    'parking',
    'hours',
    'covid',
    'policy',
    'direction',
    'payment',
    'documents',
    'prepare',
]

APPOINTMENT_KEYWORDS = {
    AppointmentType.followup: ['follow-up', 'follow up', 'recheck'],
    AppointmentType.physical: ['physical', 'annual', 'checkup'],
    AppointmentType.specialist: ['specialist', 'neurolog', 'cardiolog'],
}

TIME_PREFERENCES = {
    'morning': ['morning', 'am', 'before noon'],
    'afternoon': ['afternoon', 'after lunch'],
    'evening': ['evening', 'pm', 'after work'],
}

PATIENT_FIELDS = ['name', 'phone', 'email', 'is_first_visit']


@dataclass
class PatientProfile:
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    is_first_visit: Optional[bool] = None

    def missing_fields(self) -> List[str]:
        missing = []
        for field in PATIENT_FIELDS:
            if getattr(self, field) in (None, ''):
                missing.append(field)
        return missing


@dataclass
class ConversationState:
    conversation_id: str
    timezone: str
    phase: str = 'greeting'
    reason_for_visit: Optional[str] = None
    appointment_type: Optional[AppointmentType] = None
    preferred_date: Optional[date] = None
    time_preference: Optional[str] = None
    available_slots: List[TimeSlot] = field(default_factory=list)
    suggested_date: Optional[str] = None
    selected_slot: Optional[TimeSlot] = None
    patient: PatientProfile = field(default_factory=PatientProfile)
    pending_patient_field: Optional[str] = None
    latest_faq: Optional[dict] = None
    confirmation: Optional[AppointmentConfirmation] = None
    history: List[Dict[str, str]] = field(default_factory=list)

    def reset(self) -> None:
        self.phase = 'greeting'
        self.reason_for_visit = None
        self.appointment_type = None
        self.preferred_date = None
        self.time_preference = None
        self.available_slots.clear()
        self.suggested_date = None
        self.selected_slot = None
        self.patient = PatientProfile()
        self.pending_patient_field = None
        self.latest_faq = None
        self.confirmation = None
        self.history.clear()

    def serialize(self) -> Dict[str, Optional[str]]:
        return {
            'phase': self.phase,
            'appointment_type': self.appointment_type.value if self.appointment_type else None,
            'preferred_date': self.preferred_date.isoformat() if self.preferred_date else None,
            'time_preference': self.time_preference,
            'selected_slot': self.selected_slot.start_time if self.selected_slot else None,
            'patient_name': self.patient.name,
        }


def _normalize(text: str) -> str:
    return text.strip().lower()


def _looks_like_restart(text: str) -> bool:
    normalized = _normalize(text)
    return 'start over' in normalized or 'restart' in normalized or 'reset' in normalized


def _is_faq_question(text: str) -> bool:
    lowered = _normalize(text)
    return any(keyword in lowered for keyword in FAQ_KEYWORDS)


def _is_appointment_related(text: str) -> bool:
    """Check if the message is related to appointments, scheduling, or clinic services."""
    lowered = _normalize(text)
    
    # Off-topic keywords that should NOT be considered appointment-related
    # These are strong indicators of off-topic content
    strong_off_topic_keywords = [
        'pizza', 'cheese', 'car', 'vehicle', 'buy', 'purchase', 'sell', 'shopping',
        'weather', 'temperature', 'rain', 'snow', 'joke', 'funny', 'recipe', 'cooking',
        'movie', 'music', 'sport', 'game', 'play', 'watch', 'listen', 'read',
        'travel', 'vacation', 'hotel', 'restaurant', 'food', 'drink', 'eat',
    ]
    
    # Check for strong off-topic indicators first
    has_strong_off_topic = any(keyword in lowered for keyword in strong_off_topic_keywords)
    
    # Appointment-related keywords
    appointment_keywords = [
        'appointment', 'schedule', 'book', 'visit', 'doctor', 'clinic', 'medical',
        'consultation', 'checkup', 'exam', 'physical', 'followup', 'follow-up',
        'available', 'time', 'date', 'slot', 'reschedule', 'cancel', 'cancelation',
        'patient', 'sick', 'pain', 'symptom', 'treatment', 'prescription', 'medication',
        'insurance', 'bill', 'payment', 'parking', 'hours', 'location', 'address',
        'phone', 'contact', 'email', 'name', 'first visit', 'new patient',
        'see a doctor', 'make an appointment', 'need to see', 'want to see a doctor',
    ]
    
    # Check if any appointment-related keyword is present
    has_appointment = any(keyword in lowered for keyword in appointment_keywords)
    
    # If it has strong off-topic keywords, it's definitely off-topic
    # UNLESS it also has appointment keywords (e.g., "I want to buy medicine" - still appointment related)
    if has_strong_off_topic and not has_appointment:
        return False
    
    # Special case: "I want [non-appointment thing]" is off-topic
    if 'want' in lowered and has_strong_off_topic:
        return False
    
    # Check for date/time mentions (likely appointment-related)
    if any(word in lowered for word in ['today', 'tomorrow', 'monday', 'tuesday', 'wednesday', 
                                         'thursday', 'friday', 'saturday', 'sunday', 'week', 
                                         'morning', 'afternoon', 'evening', 'next']):
        return True
    
    return has_appointment


def _infer_appointment_type(text: str) -> Optional[AppointmentType]:
    lowered = _normalize(text)
    for appointment_type, keywords in APPOINTMENT_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return appointment_type
    if 'headache' in lowered or 'consultation' in lowered or 'visit' in lowered:
        return AppointmentType.consultation
    return None


def _extract_date(text: str) -> Optional[date]:
    try:
        parsed = date_parser.parse(text, fuzzy=True, default=datetime.now())
        candidate = parsed.date()
        today = datetime.now().date()
        if candidate < today:
            return None
        return candidate
    except (ValueError, OverflowError):
        return None


def _extract_time_preference(text: str) -> Optional[str]:
    lowered = _normalize(text)
    for label, keywords in TIME_PREFERENCES.items():
        if any(keyword in lowered for keyword in keywords):
            return label
    return None


def _format_slot(slot: TimeSlot, timezone: str) -> str:
    text = slot.start_time
    if text.endswith('Z'):
        text = text.replace('Z', '+00:00')
    slot_dt = datetime.fromisoformat(text)
    try:
        from zoneinfo import ZoneInfo

        zone = ZoneInfo(timezone)
    except Exception:
        zone = None
    if slot_dt.tzinfo is None and zone:
        slot_dt = slot_dt.replace(tzinfo=zone)
    if zone:
        slot_dt = slot_dt.astimezone(zone)
    return slot_dt.strftime('%A, %b %d at %I:%M %p').lstrip('0')


def _match_slot_selection(user_text: str, slots: List[TimeSlot], timezone: str) -> Optional[TimeSlot | str]:
    lowered = _normalize(user_text)
    if 'none' in lowered or "don't work" in lowered:
        return 'none'
    for index, slot in enumerate(slots, start=1):
        if f'{index}' in lowered or f'option {index}' in lowered:
            return slot
        start_label = _format_slot(slot, timezone).split(' at ')[-1].lower()
        start_plain = start_label.replace(' ', '')
        if any(token in lowered for token in [start_label, start_plain]):
            return slot
    return None


def _extract_patient_detail(field: str, text: str) -> Optional[str | bool]:
    if field == 'name':
        cleaned = text.strip()
        return cleaned if cleaned else None
    if field == 'phone':
        digits = re.sub(r'\D', '', text)
        if len(digits) >= 10:
            return digits
        return None
    if field == 'email':
        match = re.search(r'[\w\.-]+@[\w\.-]+', text)
        return match.group(0) if match else None
    if field == 'is_first_visit':
        lowered = _normalize(text)
        if any(word in lowered for word in ['yes', 'first', 'new']):
            return True
        if any(word in lowered for word in ['no', 'been', 'returning']):
            return False
        return None
    return None


class SchedulingAgent:
    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.faq_pipeline = FAQRAGPipeline(settings=settings)
        self.llm = LLMClient(settings)
        self._conversations: Dict[str, ConversationState] = {}

    def _state(self, conversation_id: str) -> ConversationState:
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = ConversationState(
                conversation_id=conversation_id,
                timezone=self.settings.timezone,
            )
        return self._conversations[conversation_id]

    async def handle_message(self, message: ChatMessage) -> ChatResponse:
        state = self._state(message.conversation_id)
        state.history.append({'role': 'user', 'content': message.content})

        if _looks_like_restart(message.content):
            state.reset()
            reply = await self._generate_llm_response(message.content, state)
            state.history.append({'role': 'assistant', 'content': reply})
            return self._build_response(state, reply)

        # Check if question is completely unrelated to appointments/clinic
        if not _is_appointment_related(message.content) and not _is_faq_question(message.content):
            # Off-topic question - redirect politely
            if self.llm.enabled:
                redirect_context = (
                    "The user asked a question that is completely unrelated to appointments, scheduling, "
                    "or clinic services (like 'I want pizza' or 'I want a car'). Politely redirect them by saying "
                    "you don't have information about that topic, but you're here to help them book an appointment. "
                    "Be friendly and helpful. Example: 'I don't have information about that, but I'm here to help you "
                    "book an appointment! Would you like to schedule a visit?'"
                )
                reply = await self._generate_llm_response(
                    message.content, state, additional_context=redirect_context
                )
            else:
                # Fallback response when LLM not available
                reply = (
                    "I don't have information about that, but I'm here to help you book an appointment! "
                    "Would you like to schedule a visit, or do you have any questions about our clinic services?"
                )
            state.history.append({'role': 'assistant', 'content': reply})
            return self._build_response(state, reply)

        # Check for FAQ questions - use RAG but let LLM format the response
        if _is_faq_question(message.content):
            faq_answer = self.faq_pipeline.answer(message.content)
            state.latest_faq = faq_answer
            # Let LLM generate a natural response incorporating the FAQ answer
            faq_context = f"FAQ Answer: {faq_answer['answer']}"
            reply = await self._generate_llm_response(
                message.content, state, additional_context=faq_context
            )
            state.history.append({'role': 'assistant', 'content': reply})
            return self._build_response(state, reply)

        # Handle simple responses like "no", "yes", "any date"
        lowered_msg = _normalize(message.content)
        if lowered_msg in ['no', 'nope', 'nah']:
            # User said no - check context
            if state.phase == 'collecting_needs' and not state.reason_for_visit:
                reply = "No problem! If you'd like to book an appointment later, just let me know. Is there anything else I can help you with?"
            elif state.preferred_date:
                # They might be saying no to the date
                state.preferred_date = None
                reply = "Got it! Would you like to try a different date, or would you prefer to schedule later?"
            else:
                reply = "I understand. How else can I help you today?"
            state.history.append({'role': 'assistant', 'content': reply})
            return self._build_response(state, reply)
        
        if 'any date' in lowered_msg or 'anytime' in lowered_msg or 'any time' in lowered_msg:
            # User is flexible with dates
            if not state.preferred_date:
                # Set a default date (tomorrow)
                from datetime import date, timedelta
                state.preferred_date = date.today() + timedelta(days=1)
            if not state.appointment_type:
                state.appointment_type = AppointmentType.consultation
            # Try to get slots
            if state.preferred_date and state.appointment_type:
                slots_result = await self._suggest_slots(state)
                state.history.append({'role': 'assistant', 'content': slots_result})
                return self._build_response(state, slots_result)
        
        # Extract structured data first (dates, times, etc.)
        await self._extract_structured_data(state, message.content)
        
        # Check if we need to perform actions (like fetching slots or booking)
        action_result = await self._handle_actions(state, message.content)
        
        # Generate natural LLM response
        try:
            reply = await self._generate_llm_response(
                message.content, state, action_result=action_result
            )
        except Exception as e:
            logger.exception(f'LLM generation failed: {e}')
            # Fallback to smart rule-based
            reply = await self._smart_fallback_response(state, message.content, None)
        
        state.history.append({'role': 'assistant', 'content': reply})
        return self._build_response(state, reply)

    async def _smart_fallback_response(
        self,
        state: ConversationState,
        user_message: str,
        additional_context: str | None = None,
    ) -> str:
        """Smarter rule-based fallback when LLM is not available."""
        lowered = _normalize(user_message)
        
        # Handle "can you help me" or similar continuation requests
        if any(phrase in lowered for phrase in ['can you help', 'help me', 'yes', 'sure', 'ok', 'okay', 'please']):
            # Check conversation context
            if state.phase == 'greeting' or not state.reason_for_visit:
                state.phase = 'collecting_needs'
                return 'Of course! I\'d be happy to help you book an appointment. What brings you in today, and when would you like to schedule?'
            elif state.preferred_date and state.appointment_type:
                # They might be confirming, try to get slots
                return await self._suggest_slots(state)
            else:
                return 'Great! Could you tell me the reason for your visit and your preferred date?'
        
        # Handle booking-related messages
        if any(word in lowered for word in ['book', 'appointment', 'schedule', 'visit']):
            if not state.reason_for_visit:
                state.phase = 'collecting_needs'
                return 'I\'d be happy to help you book an appointment! What\'s the reason for your visit?'
        
        # Fall back to regular scheduling logic
        return await self._handle_scheduling_logic(state, user_message)

    async def _handle_scheduling_logic(self, state: ConversationState, user_text: str) -> str:
        if state.phase == 'greeting':
            state.phase = 'collecting_needs'
            return 'Hi there! I\'m happy to help with your visit. Could you share the reason for your appointment and when you\'d like to come in?'

        if not state.reason_for_visit:
            state.reason_for_visit = user_text.strip()

        appointment_type = _infer_appointment_type(user_text)
        if appointment_type:
            state.appointment_type = appointment_type
        elif not state.appointment_type:
            state.appointment_type = AppointmentType.consultation

        date_candidate = _extract_date(user_text)
        if date_candidate:
            state.preferred_date = date_candidate

        time_pref = _extract_time_preference(user_text)
        if time_pref:
            state.time_preference = time_pref

        if state.available_slots:
            selection = _match_slot_selection(user_text, state.available_slots, state.timezone)
            if selection == 'none':
                state.available_slots.clear()
                state.selected_slot = None
                return 'Thanks for letting me know. Are there other days or times that fit better?'
            if isinstance(selection, TimeSlot):
                state.selected_slot = selection
                state.available_slots.clear()
                state.phase = 'collect_patient_info'
                return self._next_patient_question(state)

        if state.phase == 'collect_patient_info':
            detail_response = self._capture_patient_detail(state, user_text)
            if detail_response:
                return detail_response
            if state.patient.missing_fields():
                return self._next_patient_question(state)
            return await self._finalize_booking(state)

        if state.selected_slot and not state.patient.missing_fields():
            return await self._finalize_booking(state)

        if state.preferred_date and state.appointment_type:
            return await self._suggest_slots(state)
        
        # Don't repeat the same question if we've already asked it
        last_assistant_msg = None
        if state.history:
            for msg in reversed(state.history):
                if msg.get('role') == 'assistant':
                    last_assistant_msg = msg.get('content', '')
                    break
        
        # If we just asked about preferred day/time, don't ask again
        if last_assistant_msg and 'preferred day or time' in last_assistant_msg.lower():
            if not state.reason_for_visit:
                return "I'd be happy to help! Could you tell me what brings you in today?"
            else:
                return "Great! Let me check what dates work best. What's your preferred day?"
        
        return 'Got it! Do you have a preferred day or time of day so I can check availability?'

    async def _suggest_slots(self, state: ConversationState) -> str:
        preferences = AvailabilityPreferences(
            appointment_type=state.appointment_type,
            target_date=state.preferred_date,
            timezone=self.settings.timezone,
            time_of_day=state.time_preference,
        )
        try:
            suggested_date, slots = await find_best_slots(preferences, self.settings)
        except Exception as exc:  # CalendlyIntegrationError handled upstream
            logger.exception('Availability lookup failed')
            return 'I had trouble checking availability. Could you try again or provide another date?'

        if not slots:
            return 'It looks like that day is fully booked. Would another day this week work, or should I place you on the callback list?'

        state.available_slots = slots
        state.suggested_date = suggested_date
        lines = ['Here are a few openings that match your preferences:']
        for index, slot in enumerate(slots, start=1):
            lines.append(f"{index}. {_format_slot(slot, self.settings.timezone)}")
        lines.append('Let me know which option works or if none of these fit.')
        return '\n'.join(lines)

    def _next_patient_question(self, state: ConversationState) -> str:
        missing = state.patient.missing_fields()
        if not missing:
            return 'Perfect. I have everything I need to book this visit.'
        field = missing[0]
        state.pending_patient_field = field
        questions = {
            'name': 'Could you please share the patient\'s full name?',
            'phone': 'What is the best phone number to reach you for reminders?',
            'email': 'What is your email address?',
            'is_first_visit': 'Is this your first visit with HealthCare Plus Clinic?',
        }
        return questions[field]

    def _capture_patient_detail(self, state: ConversationState, user_text: str) -> Optional[str]:
        missing = state.patient.missing_fields()
        if not missing:
            return None
        field = state.pending_patient_field or missing[0]
        value = _extract_patient_detail(field, user_text)
        if value in (None, ''):
            prompts = {
                'name': 'I want to make sure I spell it correctly—what\'s the full name?',
                'phone': 'I didn\'t catch the number. Could you share a 10-digit phone number?',
                'email': 'That email didn\'t go through. Could you double-check it?',
                'is_first_visit': 'Is this your first visit with us (yes or no)?',
            }
            state.pending_patient_field = field
            return prompts[field]
        setattr(state.patient, field, value)
        state.pending_patient_field = None
        remaining = state.patient.missing_fields()
        if remaining:
            return self._next_patient_question(state)
        return None

    async def _finalize_booking(self, state: ConversationState) -> str:
        if not state.selected_slot:
            return 'Let me confirm a time slot before booking.'
        slot_time = state.selected_slot.start_time
        slot_dt = datetime.fromisoformat(slot_time.replace('Z', '+00:00'))
        booking = AppointmentBooking(
            appointment_type=state.appointment_type,
            date=slot_dt.date().isoformat(),
            start_time=slot_dt.strftime('%H:%M'),
            patient=PatientInfo(
                name=state.patient.name or 'Patient',
                email=state.patient.email or 'patient@example.com',
                phone=state.patient.phone or '0000000000',
                reason_for_visit=state.reason_for_visit or 'General consultation',
                is_first_visit=state.patient.is_first_visit if state.patient.is_first_visit is not None else True,
            ),
            reason=state.reason_for_visit or 'General consultation',
        )
        try:
            confirmation = await submit_booking(booking, self.settings)
        except Exception as exc:
            logger.exception('Booking failed')
            return 'I hit a snag booking that time. Could we try another slot or give me a moment to retry?'

        state.confirmation = AppointmentConfirmation(
            booking_id=confirmation.booking_id,
            status=confirmation.status,
            confirmation_code=confirmation.confirmation_code or 'Pending',
            details=confirmation.details,
        )
        state.phase = 'completed'
        return (
            f"All set! I reserved { _format_slot(state.selected_slot, self.settings.timezone) } "
            f"for {state.patient.name}. Your confirmation details are shown above. "
            'Is there anything else I can help you with today?'
        )

    async def _generate_llm_response(
        self,
        user_message: str,
        state: ConversationState,
        additional_context: str | None = None,
        action_result: str | None = None,
    ) -> str:
        """Generate a natural LLM response based on conversation context."""
        if not self.llm.enabled:
            # Fallback to smarter rule-based if LLM not available
            return await self._smart_fallback_response(state, user_message, additional_context)
        
        try:
            # Prepare available slots for context
            available_slots = None
            if state.available_slots:
                available_slots = [
                    {
                        'start_time': slot.start_time,
                        'end_time': slot.end_time,
                        'available': slot.available,
                    }
                    for slot in state.available_slots
                ]
            
            # Build conversation messages
            messages = build_conversation_messages(
                user_message=user_message,
                conversation_history=state.history,
                current_state=state.serialize(),
                available_slots=available_slots,
            )
            
            # Add additional context if provided
            if additional_context or action_result:
                context_text = ""
                if additional_context:
                    context_text += f"\n\nAdditional context: {additional_context}"
                if action_result:
                    context_text += f"\n\nAction result: {action_result}"
                messages[-1]['content'] += context_text
            
            # Generate response
            response = await self.llm.generate(messages, temperature=0.7)
            return response
        except Exception:
            logger.exception('LLM response generation failed')
            # Fallback to rule-based
            return await self._handle_scheduling_logic(state, user_message)

    async def _extract_structured_data(self, state: ConversationState, user_text: str) -> None:
        """Extract structured data (dates, times, appointment types) from user message."""
        # Extract appointment type
        appointment_type = _infer_appointment_type(user_text)
        if appointment_type:
            state.appointment_type = appointment_type
        elif not state.appointment_type:
            state.appointment_type = AppointmentType.consultation
        
        # Extract date
        date_candidate = _extract_date(user_text)
        if date_candidate:
            state.preferred_date = date_candidate
        
        # Extract time preference
        time_pref = _extract_time_preference(user_text)
        if time_pref:
            state.time_preference = time_pref
        
        # Extract reason if not set
        if not state.reason_for_visit and len(user_text.strip()) > 10:
            # Only set if it's a substantial message (not just "yes", "ok", etc.)
            state.reason_for_visit = user_text.strip()

    async def _handle_actions(self, state: ConversationState, user_text: str) -> str | None:
        """Handle actions like fetching slots, selecting slots, collecting patient info, booking."""
        # Handle slot selection if slots are available
        if state.available_slots:
            selection = _match_slot_selection(user_text, state.available_slots, state.timezone)
            if selection == 'none':
                state.available_slots.clear()
                state.selected_slot = None
                return "User declined all available slots"
            if isinstance(selection, TimeSlot):
                state.selected_slot = selection
                state.available_slots.clear()
                state.phase = 'collect_patient_info'
                return f"User selected slot: {selection.start_time}"

        # Handle patient info collection
        if state.phase == 'collect_patient_info':
            detail_response = self._capture_patient_detail(state, user_text)
            if detail_response:
                return None  # Still collecting info
            if not state.patient.missing_fields():
                # All info collected, ready to book
                await self._finalize_booking(state)
                return f"Booking completed for {state.patient.name}"

        # Check if we should fetch slots
        if state.preferred_date and state.appointment_type and not state.available_slots:
            try:
                slots_result = await self._suggest_slots(state)
                return f"Fetched available slots: {len(state.available_slots)} slots found"
            except Exception as exc:
                logger.exception('Failed to fetch slots')
                return f"Error fetching slots: {str(exc)}"

        return None

    async def _polish(self, message: str) -> str:
        if not self.llm.enabled:
            return message
        try:
            polished = await self.llm.generate(build_polish_messages(message))
            return polished
        except Exception:
            logger.exception('LLM polish failed')
            return message

    def _build_response(self, state: ConversationState, message: str) -> ChatResponse:
        assistant_message = AssistantMessage(content=message)
        return ChatResponse(
            messages=[assistant_message],
            state=state.serialize(),
            appointment_confirmation=state.confirmation,
        )


def get_agent() -> SchedulingAgent:
    return SchedulingAgent(get_settings())
