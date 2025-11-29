from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from backend.api.chat import router as chat_router
from backend.api.calendly_integration import router as calendly_router
from backend.models.settings import get_settings


def create_app() -> FastAPI:
    load_dotenv()
    settings = get_settings()

    app = FastAPI(
        title="Medical Appointment Scheduling Agent",
        description="Conversational agent that books appointments via Calendly and answers FAQs.",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost:{settings.frontend_port}",
            f"http://127.0.0.1:{settings.frontend_port}",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["system"])
    async def health_check():
        return {"status": "ok", "clinic": settings.clinic_name}

    app.include_router(chat_router)
    app.include_router(calendly_router)

    return app


app = create_app()
