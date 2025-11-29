from datetime import date
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parents[1]))

import pytest

from backend.agent.scheduling_agent import SchedulingAgent
from backend.models.schemas import (
    AppointmentType,
    BookingResponse,
    ChatMessage,
    TimeSlot,
)
from backend.models.settings import AppSettings
from backend.rag import faq_rag
from backend.tools import availability_tool


@pytest.fixture(autouse=True)
def patch_faq_pipeline(monkeypatch):
    class FakeFAQ:
        def __init__(self, *args, **kwargs):
            pass

        def answer(self, question):
            return {'answer': 'We accept all major insurance providers.', 'sources': []}

    monkeypatch.setattr('backend.agent.scheduling_agent.FAQRAGPipeline', lambda settings=None: FakeFAQ())


@pytest.fixture(autouse=True)
def disable_llm(monkeypatch):
    class DummyLLM:
        enabled = False

        async def generate(self, *args, **kwargs):
            return ''

    def _dummy(settings):
        return DummyLLM()

    monkeypatch.setattr('backend.agent.scheduling_agent.LLMClient', _dummy)


@pytest.mark.asyncio
async def test_scheduling_agent_full_flow(monkeypatch):
    async def fake_find_best_slots(preferences, settings):
        return (
            preferences.target_date.isoformat(),
            [
                TimeSlot(start_time='2024-01-16T14:00:00+00:00', end_time='2024-01-16T14:30:00+00:00'),
                TimeSlot(start_time='2024-01-16T15:00:00+00:00', end_time='2024-01-16T15:30:00+00:00'),
            ],
        )

    async def fake_submit_booking(booking, settings):
        return BookingResponse(
            booking_id='TEST-123',
            status='confirmed',
            confirmation_code='ABC123',
            details={'start_time': '2024-01-16T14:00:00+00:00', 'end_time': '2024-01-16T14:30:00+00:00'},
        )

    monkeypatch.setattr('backend.agent.scheduling_agent.find_best_slots', fake_find_best_slots)
    monkeypatch.setattr('backend.agent.scheduling_agent.submit_booking', fake_submit_booking)

    settings = AppSettings()
    agent = SchedulingAgent(settings)

    convo = 'test-conversation'

    response = await agent.handle_message(
        ChatMessage(conversation_id=convo, role='user', content='I need a physical next Tuesday afternoon')
    )
    assert 'happy to help' in response.messages[0].content.lower()

    response = await agent.handle_message(
        ChatMessage(conversation_id=convo, role='user', content='Next Tuesday afternoon would be great')
    )
    assert 'openings' in response.messages[0].content.lower()

    response = await agent.handle_message(
        ChatMessage(conversation_id=convo, role='user', content='Option 1 works for me')
    )
    assert 'full name' in response.messages[0].content.lower()

    await agent.handle_message(ChatMessage(conversation_id=convo, role='user', content='John Doe'))
    await agent.handle_message(ChatMessage(conversation_id=convo, role='user', content='555-123-4567'))
    await agent.handle_message(ChatMessage(conversation_id=convo, role='user', content='john@example.com'))
    final_response = await agent.handle_message(
        ChatMessage(conversation_id=convo, role='user', content='Yes this is my first visit')
    )

    assert 'all set' in final_response.messages[0].content.lower()
    assert final_response.appointment_confirmation.booking_id == 'TEST-123'

    restart_response = await agent.handle_message(
        ChatMessage(conversation_id=convo, role='user', content='start over')
    )
    assert restart_response.state['phase'] == 'greeting'


def test_rag_pipeline_returns_answer():
    pipeline = faq_rag.FAQRAGPipeline(settings=AppSettings())
    answer = pipeline.answer('Which insurance do you take?')
    assert 'insurance' in answer['answer'].lower()


@pytest.mark.asyncio
async def test_availability_tool_filters_by_time(monkeypatch):
    class FakeCalendly:
        async def get_available_times(self, appointment_type, date_str, timezone):
            return [
                TimeSlot(start_time=f'{date_str}T09:00:00+00:00', end_time=f'{date_str}T09:30:00+00:00', available=True),
                TimeSlot(start_time=f'{date_str}T16:00:00+00:00', end_time=f'{date_str}T16:30:00+00:00', available=True),
            ]

    monkeypatch.setattr(
        'backend.tools.availability_tool.get_calendly_client', lambda settings: FakeCalendly()
    )

    preferences = availability_tool.AvailabilityPreferences(
        appointment_type=AppointmentType.consultation,
        target_date=date.today(),
        timezone='America/New_York',
        time_of_day='morning',
    )

    suggested_date, slots = await availability_tool.find_best_slots(preferences, AppSettings())
    assert len(slots) == 1
    assert 'T16:00' in slots[0].start_time
