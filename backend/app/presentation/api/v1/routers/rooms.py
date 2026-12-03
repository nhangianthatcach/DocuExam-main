"""Exam Rooms & Submissions Router."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.application.dtos import (
    AutoSaveAnswerRequest,
    CreateRoomRequest,
    ExamDTO,
    ExamRoomDTO,
    JoinRoomRequest,
    SubmissionDTO,
    SubmitExamRequest,
)
from app.application.use_cases.exams import _to_exam_dto
from app.application.use_cases.rooms import (
    AutoSaveAnswer,
    CreateExamRoom,
    JoinExamRoom,
    SubmitAndGradeExam,
    _to_room_dto,
)
from app.domain.entities import User
from app.domain.exceptions import EntityNotFoundError, RoomClosedError, RoomExpiredError
from app.domain.value_objects import Role
from app.infrastructure.ai.gemini_gateway import GeminiLLMGateway
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.persistence.repositories import (
    DatabaseTelemetryLogger,
    SQLAlchemyExamRepository,
    SQLAlchemyExamRoomRepository,
    SQLAlchemySubmissionRepository,
)
from app.presentation.dependencies import (
    get_current_user,
    get_exam_repo,
    get_llm_gateway,
    get_room_repo,
    get_submission_repo,
    get_telemetry_logger,
    require_roles,
)

router = APIRouter(prefix="/rooms", tags=["Exam Rooms"])


@router.post("", response_model=ExamRoomDTO, status_code=201)
async def create_room(
    body: CreateRoomRequest,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    room_repo: Annotated[SQLAlchemyExamRoomRepository, Depends(get_room_repo)],
) -> ExamRoomDTO:
    return await CreateExamRoom(exam_repo, room_repo).execute(
        current_user.id, body, actor_role=current_user.role
    )


@router.get("", response_model=list[ExamRoomDTO])
async def list_rooms(
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    room_repo: Annotated[SQLAlchemyExamRoomRepository, Depends(get_room_repo)],
) -> list[ExamRoomDTO]:
    rooms = await room_repo.list_by_creator(current_user.id)
    return [_to_room_dto(r) for r in rooms]


@router.post("/join", response_model=SubmissionDTO)
async def join_room(
    body: JoinRoomRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    room_repo: Annotated[SQLAlchemyExamRoomRepository, Depends(get_room_repo)],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    submission_repo: Annotated[SQLAlchemySubmissionRepository, Depends(get_submission_repo)],
) -> SubmissionDTO:
    return await JoinExamRoom(room_repo, exam_repo, submission_repo).execute(
        body.room_code, current_user.id
    )


@router.get("/{room_id}/exam", response_model=ExamDTO)
async def get_room_exam(
    room_id: UUID,
    _: Annotated[User, Depends(get_current_user)],
    room_repo: Annotated[SQLAlchemyExamRoomRepository, Depends(get_room_repo)],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
) -> ExamDTO:
    room = await room_repo.get_by_id(room_id)
    if room is None:
        raise EntityNotFoundError("ExamRoom", str(room_id))
    if not room.is_open:
        raise RoomClosedError(room.room_code)
    now = datetime.now(UTC)
    expires = room.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if now > expires:
        raise RoomExpiredError(room.room_code)

    exam = await exam_repo.get_by_id(room.exam_id)
    if exam is None:
        raise EntityNotFoundError("Exam", str(room.exam_id))
    dto = _to_exam_dto(exam)
    # Hide answer keys and grading rubrics when fetching a room exam
    for q in dto.questions:
        q.correct_answer = ""
        q.rubric = ""
    return dto


@router.put("/submissions/{submission_id}/autosave", response_model=SubmissionDTO)
async def autosave_answer(
    submission_id: UUID,
    body: AutoSaveAnswerRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    submission_repo: Annotated[SQLAlchemySubmissionRepository, Depends(get_submission_repo)],
) -> SubmissionDTO:
    return await AutoSaveAnswer(submission_repo).execute(submission_id, current_user.id, body)


@router.post("/submissions/{submission_id}/submit", response_model=SubmissionDTO)
async def submit_exam(
    submission_id: UUID,
    body: SubmitExamRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    submission_repo: Annotated[SQLAlchemySubmissionRepository, Depends(get_submission_repo)],
    room_repo: Annotated[SQLAlchemyExamRoomRepository, Depends(get_room_repo)],
    exam_repo: Annotated[SQLAlchemyExamRepository, Depends(get_exam_repo)],
    llm_gateway: Annotated[GeminiLLMGateway, Depends(get_llm_gateway)],
    telemetry_logger: Annotated[DatabaseTelemetryLogger, Depends(get_telemetry_logger)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SubmissionDTO:
    return await SubmitAndGradeExam(
        submission_repo=submission_repo,
        room_repo=room_repo,
        exam_repo=exam_repo,
        llm_gateway=llm_gateway,
        telemetry_logger=telemetry_logger,
        model_name=settings.gemini_generation_model,
    ).execute(submission_id, current_user.id, body)
