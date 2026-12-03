"""FastAPI Application Entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.presentation.api.v1.routers import (
    admin,
    analytics,
    auth,
    documents,
    exams,
    rooms,
)
from app.presentation.exception_handlers import register_exception_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title="DocuExam AI API",
        version="0.1.0",
        description="Automated Exam Generation & Short-Essay Grading with Hybrid RAG",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    api_prefix = "/api/v1"
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(documents.router, prefix=api_prefix)
    app.include_router(exams.router, prefix=api_prefix)
    app.include_router(rooms.router, prefix=api_prefix)
    app.include_router(analytics.router, prefix=api_prefix)
    app.include_router(admin.router, prefix=api_prefix)

    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
