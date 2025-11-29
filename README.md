# Medical Appointment Scheduling Agent

Conversational assistant that helps patients schedule, reschedule, or cancel medical appointments through a real Calendly integration. The backend orchestrates scheduling logic, FAQ retrieval, and booking confirmation while the React frontend offers a patient-friendly chat UI.

![Architecture Diagram](architecture_diagram.png)

## Key Features

- FastAPI backend with `/api/chat` entrypoint and Calendly proxy endpoints.
- Stateful scheduling agent with empathetic responses, FAQ handling, and edge-case flows.
- Mock Calendly integration for availability lookup and booking confirmation (can be replaced with real Calendly API if needed).
- Lightweight RAG pipeline powered by clinic JSON data + custom vector store.
- React chat interface with status badges and confirmation panel.
- Pytest coverage for RAG, availability tool filtering, and end-to-end agent flows.

## Tech Stack

- **Backend:** Python 3.10+, FastAPI, HTTPX, Pydantic.
- **LLM:** Configurable LLM provider (OpenAI, Groq, Hugging Face, or Ollama) for natural language understanding and generation.
- **Calendly:** REST API via personal API key and event types.
- **RAG:** Custom hash-based embeddings + in-memory cosine similarity vector store.
- **Frontend:** React + Vite + Tailwind CSS.

## Project Layout

```
backend/    # FastAPI app, agent, tools, RAG pipeline
frontend/   # React SPA with chat experience
data/       # Clinic FAQs and doctor schedule JSON sources
tests/      # Pytest suite
.env.example
requirements.txt
architecture_diagram.png
medical.plan.md          # Provided assessment plan (do not edit)
```

## Setup Instructions

### 1. Clone & Python Environment

```bash
git clone <repo>
cd medical-appointment-scheduling-agent
python -m venv .venv
.venv\\Scripts\\activate  # Windows
pip install -r requirements.txt
```

### 2. Environment Variables

Copy `.env.example` → `.env` and fill in:

**Required:**

- `LLM_PROVIDER` - Set to `huggingface` (default, free, no API key needed) or `groq`, `openai`, `ollama`
- `LLM_MODEL` - Model name based on your provider choice

**Optional:**

- `OPENAI_API_KEY` - Only if using OpenAI
- `GROQ_API_KEY` - Only if using Groq (free tier available)
- `HUGGINGFACE_API_KEY` - Optional, improves rate limits for Hugging Face
- `CALENDLY_API_KEY`, `CALENDLY_USER_URL` - Only if using real Calendly API (currently using mock)
- `CLINIC_NAME`, `CLINIC_PHONE`, `TIMEZONE` - Customize clinic details (has defaults)

See `.env.example` for all available options and detailed descriptions.

### 3. Backend

```bash
uvicorn backend.main:app --reload --port 8000
```

Endpoints:

- `GET /health` – readiness check.
- `POST /api/chat` – main conversational loop (expects `{conversation_id, role, content}`).
- `GET /api/calendly/availability` & `POST /api/calendly/book` – endpoints that use the mock Calendly client (or real Calendly API if configured).

### 4. Frontend

```bash
cd frontend
npm install
npm run dev  # Proxy to http://localhost:8000 via Vite config
```

The SPA stores a `conversationId` in local storage so the backend can maintain state across refreshes.

### 5. Tests

```bash
pytest
```

The suite covers:

- Scheduling agent happy-path including slot selection and booking confirmation.
- RAG pipeline retrieval against clinic data.
- Availability tool filtering by time-of-day using mocked Calendly responses.

## System Design Highlights

### Conversational Agent Flow

1. **Greeting & Need Discovery** – collects reason for visit, appointment type, and timing preference.
2. **Slot Recommendation** – calls `find_best_slots` which fetches Calendly availability and filters based on time-of-day and flexibility window.
3. **Patient Intake** – sequentially gathers name, phone, email, and first-visit status with validation.
4. **Booking** – calls Calendly booking tool; returns `AppointmentConfirmation` object consumed by frontend.
5. **FAQ Interruptions** – message classifier detects insurance/policy/etc. keywords and queries the RAG pipeline without losing scheduling context.
6. **Edge Cases** – handles no slots available, user restarts, missing contact info, and Calendly failures with clear responses.

### Calendly Integration

- `backend/api/mock_calendly_client.py` provides a mock Calendly API implementation that simulates availability lookup and booking. It dynamically maps appointment types to event types, fetches availability windows, and books events.
- Tools (`availability_tool.py`, `booking_tool.py`) encapsulate scheduling rules (time buckets, buffer handling, name parsing) so both API and agent reuse the same logic.

### RAG Pipeline

- `data/clinic_info.json` contains clinic FAQs grouped by topic.
- `EmbeddingClient` produces normalized bag-of-words vectors (no heavyweight ML dependency) and stores them via a simple in-memory vector store.
- `FAQPipeline.answer()` retrieves the top matches and returns context for the agent to cite when answering questions mid-scheduling.

### Frontend Experience

- `ChatInterface.jsx` manages messages, error states, and conversation status.
- Auto-scroll chat log, Shift+Enter for multi-line entry, disabled send button while awaiting backend.
- Right column shows the current scheduling phase, captured preferences, and confirmation card once booked.

### Logging & Error Handling

- Calendly failures and booking issues are logged server-side with `fastapi.logger`.
- API responses return HTTP 503/502 when external services fail, allowing the agent to craft graceful fallback messages.

## Scheduling Logic Reference

- **Appointment types & durations** drive slot filtering and booking duration using `data/doctor_schedule.json`.
- **Time buckets** (`morning`, `afternoon`, `evening`) map to hour ranges; ambiguous responses (e.g., “around 3”) rely on follow-up questions from the agent.
- **State serialization** returned in every chat response allows the frontend to display progress and aids debugging.

## Development Notes

- The included `medical.plan.md` describes every milestone completed; keep it untouched per assessment rules.
- `architecture_diagram.png` was generated programmatically via Pillow to ensure the repo is self-contained.
- The RAG implementation is intentionally lightweight to remain compatible with Python 3.13 environments where some ML wheels are unavailable.

Happy building! Let me know if you run into Calendly API constraints or need to adapt the clinic data.
