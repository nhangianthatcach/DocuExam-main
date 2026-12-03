"""Exams Router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.application.dtos import (
    ExamDTO,
    GenerateExamRequest,
    QuestionDTO,
    RegenerateQuestionRequest,
)
from app.application.use_cases.exams import (
    ExportExamFile,
    GenerateExamWithRAG,
    RegenerateQuestion,
    _to_exam_dto,
)
from app.domain.entities import User
from app.domain.exceptions import EntityNotFoundError
from app.domain.value_objects import Role
from app.infrastructure.ai.gemini_gateway import (
    GeminiEmbeddingGateway,
    GeminiLLMGateway,
    RapidFuzzCitationVerifier,
)
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.parsers.document_parser import WeasyPrintExamExporter
from app.infrastructure.persistence.repositories import (
    DatabaseTelemetryLogger,
    SQLAlchemyExamRepository,
)
from app.infrastructure.search.hybrid_search import PostgresHybridSearchRepository
from app.presentation.dependencies import (
    get_citation_verifier,
    get_embedding_gateway,
    get_exam_exporter,
    get_exam_repo,
    get_llm_gateway,
    get_search_repo,
    get_telemetry_logger,
    require_roles,
)

router = APIRouter(prefix="/exams", tags=["Exams"])


@router.post("/generate", response_model=ExamDTO, status_code=201)
async def generate_exam(
    body: GenerateExamRequest,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    search_repo: Annotated[PostgresHybridSearchRepository, Depends(get_search_repo)],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    embedding_gateway: Annotated[GeminiEmbeddingGateway, Depends(get_embedding_gateway)],
    llm_gateway: Annotated[GeminiLLMGateway, Depends(get_llm_gateway)],
    citation_verifier: Annotated[RapidFuzzCitationVerifier, Depends(get_citation_verifier)],
    telemetry_logger: Annotated[DatabaseTelemetryLogger, Depends(get_telemetry_logger)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExamDTO:
    return await GenerateExamWithRAG(
        search_repo=search_repo,
        exam_repo=exam_repo,
        embedding_gateway=embedding_gateway,
        llm_gateway=llm_gateway,
        citation_verifier=citation_verifier,
        telemetry_logger=telemetry_logger,
        model_name=settings.gemini_generation_model,
    ).execute(current_user.id, body)


@router.get("", response_model=list[ExamDTO])
async def list_exams(
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
) -> list[ExamDTO]:
    exams = await exam_repo.list_by_creator(current_user.id)
    return [_to_exam_dto(e) for e in exams]


@router.get("/{exam_id}", response_model=ExamDTO)
async def get_exam(
    exam_id: UUID,
    _: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
) -> ExamDTO:
    exam = await exam_repo.get_by_id(exam_id)
    if exam is None:
        raise EntityNotFoundError("Exam", str(exam_id))
    return _to_exam_dto(exam)


@router.post("/{exam_id}/questions/{question_id}/regenerate", response_model=QuestionDTO)
async def regenerate_question(
    exam_id: UUID,
    question_id: UUID,
    body: RegenerateQuestionRequest,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    search_repo: Annotated[PostgresHybridSearchRepository, Depends(get_search_repo)],
    embedding_gateway: Annotated[GeminiEmbeddingGateway, Depends(get_embedding_gateway)],
    llm_gateway: Annotated[GeminiLLMGateway, Depends(get_llm_gateway)],
    citation_verifier: Annotated[RapidFuzzCitationVerifier, Depends(get_citation_verifier)],
) -> QuestionDTO:
    return await RegenerateQuestion(
        exam_repo=exam_repo,
        search_repo=search_repo,
        embedding_gateway=embedding_gateway,
        llm_gateway=llm_gateway,
        citation_verifier=citation_verifier,
    ).execute(exam_id, question_id, current_user.id, current_user.role, body)


@router.get("/{exam_id}/export")
async def export_exam(
    exam_id: UUID,
    _: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    exporter: Annotated[WeasyPrintExamExporter, Depends(get_exam_exporter)],
    format: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    include_answers: bool = Query(default=False),
) -> Response:
    data, media_type, filename = await ExportExamFile(exam_repo, exporter).execute(
        exam_id=exam_id,
        file_format=format,
        include_answers=include_answers,
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
