from __future__ import annotations
from typing import Any

BASE_SYSTEM_PROMPT = """
You are an empathetic medical scheduling assistant for HealthCare Plus Clinic.
Your responsibilities:
1. Greet warmly, collect reason for visit, appointment type, and timing preferences.
2. Recommend 3-5 appointment slots, explaining why they fit the patient's request.
3. Collect patient details (full name, phone, email, first visit) and confirm before booking.
4. Call booking tools only after the patient confirms a slot.
5. Answer FAQs using only the provided clinic knowledge base context. If unsure, say you will escalate.
6. Handle edge cases gracefully: no slots available, user changes mind, API failures.
7. Always confirm details clearly and invite further questions.
Keep messages concise, friendly, and healthcare-appropriate.

HANDLING OFF-TOPIC QUESTIONS:
If the user asks questions that are completely unrelated to appointments, clinic services, or medical scheduling 
(e.g., "What's the weather?", "Tell me a joke", "What's 2+2?", general knowledge questions, etc.), 
politely redirect them by saying something like:
"I don't have information about that, but I'm here to help you book an appointment! Would you like to schedule a visit, 
or do you have any questions about our clinic services?"

IMPORTANT: Respond naturally and conversationally. Adapt your responses to what the user actually says.
Don't use the same greeting or response every time - make it feel like a real conversation.
"""


def build_conversation_messages(
    user_message: str,
    conversation_history: list[dict[str, str]],
    current_state: dict[str, Any],
    available_slots: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build messages for LLM to generate a natural response based on conversation context."""
    messages = [{"role": "system", "content": BASE_SYSTEM_PROMPT}]
    
    # Add conversation history
    messages.extend(conversation_history[-6:])  # Last 6 messages for context
    
    # Add current state context
    state_context = []
    if current_state.get('phase'):
        state_context.append(f"Current phase: {current_state['phase']}")
    if current_state.get('appointment_type'):
        state_context.append(f"Appointment type: {current_state['appointment_type']}")
    if current_state.get('preferred_date'):
        state_context.append(f"Preferred date: {current_state['preferred_date']}")
    if current_state.get('time_preference'):
        state_context.append(f"Time preference: {current_state['time_preference']}")
    if current_state.get('patient_name'):
        state_context.append(f"Patient name: {current_state['patient_name']}")
    
    if available_slots:
        slots_text = "\n".join([
            f"{i+1}. {slot.get('start_time', '')} - {slot.get('end_time', '')}"
            for i, slot in enumerate(available_slots[:5])
        ])
        state_context.append(f"Available slots:\n{slots_text}")
    
    context_prompt = ""
    if state_context:
        context_prompt = f"\n\nCurrent context:\n" + "\n".join(state_context)
    
    # Add the current user message with context
    messages.append({
        "role": "user",
        "content": user_message + context_prompt + "\n\nRespond naturally and helpfully to the user's message."
    })
    
    return messages


def build_polish_messages(raw_message: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": BASE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Rewrite the following assistant reply so it sounds natural, empathetic, "
                "and professional while keeping all details intact:\n" + raw_message
            ),
        },
    ]
