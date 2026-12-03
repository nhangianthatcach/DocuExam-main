"""Dependency Injection wiring & RBAC Role Guards."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import User
from app.domain.exceptions import ForbiddenError, UnauthorizedError
from app.domain.value_objects import Role
from app.infrastructure.ai.gemini_gateway import (
    GeminiEmbeddingGateway,
    GeminiLLMGateway,
    RapidFuzzCitationVerifier,
)
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.parsers.document_parser import (
    CompositeDocumentParser,
    WeasyPrintExamExporter,
)
from app.infrastructure.persistence.database import get_db_session
from app.infrastructure.persistence.repositories import (
    DatabaseTelemetryLogger,
    SQLAlchemyDocumentRepository,
    SQLAlchemyExamRepository,
    SQLAlchemyExamRoomRepository,
    SQLAlchemySubmissionRepository,
    SQLAlchemyTelemetryRepository,
    SQLAlchemyUserRepository,
)
from app.infrastructure.search.hybrid_search import PostgresHybridSearchRepository
from app.infrastructure.security.auth import BcryptPasswordHasher, JWTTokenService
from app.infrastructure.workers.celery_app import CeleryTaskQueue

_bearer_scheme = HTTPBearer(auto_error=False)


def get_password_hasher() -> BcryptPasswordHasher:
    return BcryptPasswordHasher()


def get_token_service(settings: Annotated[Settings, Depends(get_settings)]) -> JWTTokenService:
    return JWTTokenService(
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.access_token_expire_minutes,
    )


def get_task_queue() -> CeleryTaskQueue:
    return CeleryTaskQueue()


def get_embedding_gateway(
    settings: Annotated[Settings, Depends(get_settings)],
) -> GeminiEmbeddingGateway:
    return GeminiEmbeddingGateway(
        api_key=settings.gemini_api_key,
        model=settings.gemini_embedding_model,
        dimensions=settings.embedding_dimensions,
    )


def get_llm_gateway(settings: Annotated[Settings, Depends(get_settings)]) -> GeminiLLMGateway:
    return GeminiLLMGateway(
        api_key=settings.gemini_api_key,
        model=settings.gemini_generation_model,
    )


def get_citation_verifier() -> RapidFuzzCitationVerifier:
    return RapidFuzzCitationVerifier()


def get_document_parser() -> CompositeDocumentParser:
    return CompositeDocumentParser()


def get_exam_exporter() -> WeasyPrintExamExporter:
    return WeasyPrintExamExporter()


def get_user_repo(session: Annotated[AsyncSession, Depends(get_db_session)]) -> SQLAlchemyUserRepository:
    return SQLAlchemyUserRepository(session)


def get_document_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SQLAlchemyDocumentRepository:
    return SQLAlchemyDocumentRepository(session)


def get_search_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PostgresHybridSearchRepository:
    return PostgresHybridSearchRepository(session)


def get_exam_repo(session: Annotated[AsyncSession, Depends(get_db_session)]) -> SQLAlchemyExamRepository:
    return SQLAlchemyExamRepository(session)


def get_room_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SQLAlchemyExamRoomRepository:
    return SQLAlchemyExamRoomRepository(session)


def get_submission_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SQLAlchemySubmissionRepository:
    return SQLAlchemySubmissionRepository(session)


def get_telemetry_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SQLAlchemyTelemetryRepository:
    return SQLAlchemyTelemetryRepository(session)


def get_telemetry_logger(
    repo: Annotated[SQLAlchemyTelemetryRepository, Depends(get_telemetry_repo)],
) -> DatabaseTelemetryLogger:
    return DatabaseTelemetryLogger(repo)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    token_service: Annotated[JWTTokenService, Depends(get_token_service)],
    user_repo: Annotated[SQLAlchemyUserRepository, Depends(get_user_repo)],
) -> User:
    if credentials is None:
        raise UnauthorizedError("Missing bearer token.")
    user_id, _ = token_service.decode_access_token(credentials.credentials)
    user = await user_repo.get_by_id(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive.")
    return user


def require_roles(*allowed_roles: Role) -> Callable[..., User]:
    async def _guard(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_roles:
            raise ForbiddenError(f"Role '{current_user.role.value}' is not authorized.")
        return current_user

    return _guard
