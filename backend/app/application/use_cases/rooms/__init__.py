"""Exam Room & Student Submission/Grading Use Cases."""

import secrets
import string
import time
from datetime import UTC, datetime
from uuid import UUID

from app.application.dtos import (
    AnswerItemDTO,
    AutoSaveAnswerRequest,
    CreateRoomRequest,
    ExamRoomDTO,
    SubmissionDTO,
    SubmitExamRequest,
)
from app.domain.entities import ExamRoom, Submission, SubmissionAnswer
from app.domain.exceptions import (
    EntityNotFoundError,
    ForbiddenError,
    InvalidRoomCodeError,
    RoomClosedError,
    RoomExpiredError,
    SubmissionAlreadyCompletedError,
)
from app.domain.repositories import (
    ExamRepository,
    ExamRoomRepository,
    SubmissionRepository,
)
from app.domain.services import LLMGateway, TelemetryLogger
from app.domain.value_objects import QuestionType, Role, SubmissionStatus, TelemetryTaskType


def _generate_room_code(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _to_room_dto(room: ExamRoom) -> ExamRoomDTO:
    return ExamRoomDTO(
        id=room.id,
        exam_id=room.exam_id,
        room_code=room.room_code,
        title=room.title,
        duration_mins=room.duration_mins,
        shuffle_questions=room.shuffle_questions,
        show_answers_after=room.show_answers_after,
        is_open=room.is_open,
        expires_at=room.expires_at,
    )


def _to_submission_dto(sub: Submission) -> SubmissionDTO:
    max_total = round(sum(a.max_score for a in sub.answers), 2)
    return SubmissionDTO(
        id=sub.id,
        room_id=sub.room_id,
        student_id=sub.student_id,
        total_score=sub.total_score,
        max_total_score=max_total,
        status=sub.status,
        started_at=sub.started_at,
        submitted_at=sub.submitted_at,
        answers=[
            AnswerItemDTO(
                id=a.id,
                submission_id=a.submission_id,
                question_id=a.question_id,
                student_response=a.student_response,
                score=a.score,
                max_score=a.max_score,
                ai_feedback=a.ai_feedback,
                is_manually_adjusted=a.is_manually_adjusted,
            )
            for a in sub.answers
        ],
    )


class CreateExamRoom:
    def __init__(self, exam_repo: ExamRepository, room_repo: ExamRoomRepository) -> None:
        self._exam_repo = exam_repo
        self._room_repo = room_repo

    async def execute(
        self,
        creator_id: UUID,
        request: CreateRoomRequest,
        actor_role: Role = Role.CREATOR,
    ) -> ExamRoomDTO:
        exam = await self._exam_repo.get_by_id(request.exam_id)
        if exam is None:
            raise EntityNotFoundError("Exam", str(request.exam_id))
        if actor_role != Role.ADMIN and exam.creator_id != creator_id:
            raise ForbiddenError("You can only create rooms for your own exams.")

        room = ExamRoom(
            exam_id=request.exam_id,
            room_code=_generate_room_code(),
            title=request.title,
            duration_mins=request.duration_mins,
            expires_at=request.expires_at,
            shuffle_questions=request.shuffle_questions,
            show_answers_after=request.show_answers_after,
            is_open=True,
        )
        created = await self._room_repo.create(room)
        return _to_room_dto(created)


class JoinExamRoom:
    def __init__(
        self,
        room_repo: ExamRoomRepository,
        exam_repo: ExamRepository,
        submission_repo: SubmissionRepository,
    ) -> None:
        self._room_repo = room_repo
        self._exam_repo = exam_repo
        self._submission_repo = submission_repo

    async def execute(self, room_code: str, student_id: UUID) -> SubmissionDTO:
        normalized = room_code.strip().upper()
        room = await self._room_repo.get_by_code(normalized)
        if room is None:
            raise InvalidRoomCodeError(room_code)
        if not room.is_open:
            raise RoomClosedError(room_code)

        now = datetime.now(UTC)
        expires = room.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if now > expires:
            raise RoomExpiredError(room_code)

        existing = await self._submission_repo.get_by_room_and_student(room.id, student_id)
        if existing is not None:
            return _to_submission_dto(existing)

        exam = await self._exam_repo.get_by_id(room.exam_id)
        if exam is None:
            raise EntityNotFoundError("Exam", str(room.exam_id))

        submission = Submission(
            room_id=room.id,
            student_id=student_id,
        )
        submission.answers = [
            SubmissionAnswer(
                submission_id=submission.id,
                question_id=q.id,
                student_response="",
                max_score=float(q.payload.get("max_score", 1.0)),
            )
            for q in exam.questions
        ]
        created = await self._submission_repo.create(submission)
        return _to_submission_dto(created)


class AutoSaveAnswer:
    def __init__(self, submission_repo: SubmissionRepository) -> None:
        self._submission_repo = submission_repo

    async def execute(
        self,
        submission_id: UUID,
        student_id: UUID,
        request: AutoSaveAnswerRequest,
    ) -> SubmissionDTO:
        sub = await self._submission_repo.get_by_id(submission_id)
        if sub is None or sub.student_id != student_id:
            raise EntityNotFoundError("Submission", str(submission_id))
        if sub.status != SubmissionStatus.IN_PROGRESS:
            raise SubmissionAlreadyCompletedError()

        updated = False
        for ans in sub.answers:
            if ans.question_id == request.question_id:
                ans.student_response = request.student_response
                updated = True
                break
        if not updated:
            sub.answers.append(
                SubmissionAnswer(
                    submission_id=sub.id,
                    question_id=request.question_id,
                    student_response=request.student_response,
                )
            )

        saved = await self._submission_repo.update(sub)
        return _to_submission_dto(saved)


class SubmitAndGradeExam:
    def __init__(
        self,
        submission_repo: SubmissionRepository,
        room_repo: ExamRoomRepository,
        exam_repo: ExamRepository,
        llm_gateway: LLMGateway,
        telemetry_logger: TelemetryLogger | None = None,
        model_name: str = "gemini-2.5-flash",
    ) -> None:
        self._submission_repo = submission_repo
        self._room_repo = room_repo
        self._exam_repo = exam_repo
        self._llm_gateway = llm_gateway
        self._telemetry_logger = telemetry_logger
        self._model_name = model_name

    async def execute(
        self,
        submission_id: UUID,
        student_id: UUID,
        request: SubmitExamRequest,
    ) -> SubmissionDTO:
        sub = await self._submission_repo.get_by_id(submission_id)
        if sub is None or sub.student_id != student_id:
            raise EntityNotFoundError("Submission", str(submission_id))
        if sub.status != SubmissionStatus.IN_PROGRESS:
            raise SubmissionAlreadyCompletedError()

        room = await self._room_repo.get_by_id(sub.room_id)
        if room is None:
            raise EntityNotFoundError("ExamRoom", str(sub.room_id))
        exam = await self._exam_repo.get_by_id(room.exam_id)
        if exam is None:
            raise EntityNotFoundError("Exam", str(room.exam_id))

        incoming_map = {a.question_id: a.student_response for a in request.answers}
        existing_answer_objs = {a.question_id: a for a in sub.answers}
        question_map = {q.id: q for q in exam.questions}

        graded_answers: list[SubmissionAnswer] = []
        total_score = 0.0

        for q_id, question in question_map.items():
            prev = existing_answer_objs.get(q_id)
            student_response = incoming_map.get(
                q_id, prev.student_response if prev else ""
            ).strip()
            max_score = float(question.payload.get("max_score", 1.0))
            correct_answer = str(question.payload.get("correct_answer", ""))
            prompt_text = str(question.payload.get("prompt", ""))
            rubric_text = str(question.payload.get("rubric", ""))

            if question.type == QuestionType.MCQ:
                is_correct = student_response.lower() == correct_answer.strip().lower()
                score = max_score if is_correct else 0.0
                feedback = (
                    "Chính xác."
                    if is_correct
                    else f"Chưa chính xác. Đáp án đúng: {correct_answer}"
                )
            else:
                if not student_response:
                    score = 0.0
                    feedback = "Thí sinh bỏ trống câu trả lời."
                else:
                    start = time.perf_counter()
                    result = await self._llm_gateway.grade_short_essay(
                        question_prompt=prompt_text,
                        rubric=rubric_text,
                        correct_answer=correct_answer,
                        student_answer=student_response,
                        max_score=max_score,
                    )
                    if self._telemetry_logger is not None:
                        latency_ms = int((time.perf_counter() - start) * 1000)
                        await self._telemetry_logger.log(
                            task_type=TelemetryTaskType.GRADE_ESSAY.value,
                            model_name=self._model_name,
                            latency_ms=latency_ms,
                            is_success=True,
                        )
                    score = max(0.0, min(result.score, max_score))
                    feedback = result.feedback

            total_score += score
            graded_answers.append(
                SubmissionAnswer(
                    id=prev.id if prev else SubmissionAnswer(submission_id=sub.id, question_id=q_id).id,
                    submission_id=sub.id,
                    question_id=q_id,
                    student_response=student_response,
                    score=round(score, 2),
                    max_score=max_score,
                    ai_feedback=feedback,
                    is_manually_adjusted=False,
                )
            )

        sub.answers = graded_answers
        sub.total_score = round(total_score, 2)
        sub.status = SubmissionStatus.SUBMITTED
        sub.submitted_at = datetime.now(UTC)

        saved = await self._submission_repo.update(sub)
        return _to_submission_dto(saved)
