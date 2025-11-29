from fastapi import APIRouter, Depends

from backend.agent.scheduling_agent import SchedulingAgent
from backend.models.schemas import ChatMessage, ChatResponse
from backend.models.settings import AppSettings, get_settings

router = APIRouter(prefix='/api/chat', tags=['chat'])

_agent_instance: SchedulingAgent | None = None


def _get_agent(settings: AppSettings) -> SchedulingAgent:
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = SchedulingAgent(settings)
    return _agent_instance


@router.post('', response_model=ChatResponse)
async def chat_endpoint(payload: ChatMessage, settings: AppSettings = Depends(get_settings)) -> ChatResponse:
    agent = _get_agent(settings)
    return await agent.handle_message(payload)
