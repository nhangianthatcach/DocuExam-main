"""Concrete SQLAlchemy Repository Implementations."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.entities import (
    AITelemetryLog,
    Document,
    Exam,
    ExamRoom,
    Question,
    Submission,
    SubmissionAnswer,
    User,
)
from app.domain.repositories import (
    DocumentRepository,
    ExamRepository,
    ExamRoomRepository,
    SubmissionRepository,
    TelemetryRepository,
    UserRepository,
)
from app.domain.services import TelemetryLogger
from app.domain.value_objects import (
    DifficultyLevel,
    DocumentStatus,
    ExamStatus,
    MatrixConfig,
    QuestionType,
    Role,
    SubmissionStatus,
    TelemetryTaskType,
)
from app.infrastructure.persistence.models import (
    AITelemetryLogModel,
    DocumentModel,
    ExamModel,
    ExamRoomModel,
    QuestionModel,
    SubmissionAnswerModel,
    SubmissionModel,
    UserModel,
)


class SQLAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_entity(m: UserModel) -> User:
        return User(
            id=m.id,
            email=m.email,
            full_name=m.full_name,
            password_hash=m.password_hash,
            role=Role(m.role),
            is_active=m.is_active,
            created_at=m.created_at,
        )

    async def get_by_id(self, user_id: UUID) -> User | None:
        res = await self._session.execute(select(UserModel).where(UserModel.id == user_id))
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_email(self, email: str) -> User | None:
        res = await self._session.execute(select(UserModel).where(UserModel.email == email))
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def create(self, user: User) -> User:
        model = UserModel(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            password_hash=user.password_hash,
            role=user.role.value,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return user

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[User]:
        res = await self._session.execute(select(UserModel).offset(offset).limit(limit))
        return [self._to_entity(m) for m in res.scalars().all()]


class SQLAlchemyDocumentRepository(DocumentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_entity(m: DocumentModel) -> Document:
        return Document(
            id=m.id,
            owner_id=m.owner_id,
            filename=m.filename,
            file_hash=m.file_hash,
            file_path=m.file_path,
            status=DocumentStatus(m.status),
            error_message=m.error_message,
            page_count=m.page_count,
            pages_content=list(m.pages_content or []),
            created_at=m.created_at,
        )

    async def get_by_id(self, document_id: UUID) -> Document | None:
        res = await self._session.execute(
            select(DocumentModel).where(DocumentModel.id == document_id)
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_hash(self, owner_id: UUID, file_hash: str) -> Document | None:
        res = await self._session.execute(
            select(DocumentModel).where(
                DocumentModel.owner_id == owner_id,
                DocumentModel.file_hash == file_hash,
            )
        )
        model = res.scalars().first()
        return self._to_entity(model) if model else None

    async def list_by_owner(self, owner_id: UUID) -> list[Document]:
        res = await self._session.execute(
            select(DocumentModel)
            .where(DocumentModel.owner_id == owner_id)
            .order_by(DocumentModel.created_at.desc())
        )
        return [self._to_entity(m) for m in res.scalars().all()]

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Document]:
        res = await self._session.execute(
            select(DocumentModel)
            .order_by(DocumentModel.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return [self._to_entity(m) for m in res.scalars().all()]

    async def create(self, document: Document) -> Document:
        model = DocumentModel(
            id=document.id,
            owner_id=document.owner_id,
            filename=document.filename,
            file_hash=document.file_hash,
            file_path=document.file_path,
            status=document.status.value,
            error_message=document.error_message,
            page_count=document.page_count,
            pages_content=document.pages_content,
            created_at=document.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return document

    async def update(self, document: Document) -> Document:
        res = await self._session.execute(
            select(DocumentModel).where(DocumentModel.id == document.id)
        )
        model = res.scalar_one()
        model.status = document.status.value
        model.page_count = document.page_count
        model.pages_content = document.pages_content
        model.error_message = document.error_message
        await self._session.commit()
        return self._to_entity(model)

    async def delete(self, document_id: UUID) -> None:
        res = await self._session.execute(
            select(DocumentModel).where(DocumentModel.id == document_id)
        )
        model = res.scalar_one_or_none()
        if model:
            await self._session.delete(model)
            await self._session.commit()


class SQLAlchemyExamRepository(ExamRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _question_to_entity(m: QuestionModel) -> Question:
        return Question(
            id=m.id,
            exam_id=m.exam_id,
            type=QuestionType(m.type),
            payload=dict(m.payload or {}),
            citation_text=m.citation_text,
            page_num=m.page_num,
            match_score=m.match_score,
            chunk_id=m.chunk_id,
            order_index=m.order_index,
        )

    @classmethod
    def _to_entity(cls, m: ExamModel) -> Exam:
        mc = m.matrix_config or {}
        diff_dist = {
            DifficultyLevel(k): int(v)
            for k, v in mc.get("difficulty_distribution", {}).items()
        }
        total_q = int(mc.get("total_questions", len(m.questions) or 1))
        mcq_c = int(mc.get("mcq_count", total_q))
        essay_c = int(mc.get("essay_count", max(0, total_q - mcq_c)))
        if mcq_c + essay_c != total_q:
            mcq_c = total_q
            essay_c = 0

        matrix = MatrixConfig(
            total_questions=total_q,
            mcq_count=mcq_c,
            essay_count=essay_c,
            difficulty_distribution=diff_dist,
            topics=list(mc.get("topics", [])),
        )
        return Exam(
            id=m.id,
            creator_id=m.creator_id,
            title=m.title,
            description=str(mc.get("description", "")),
            document_ids=[UUID(d) for d in mc.get("document_ids", [])],
            matrix_config=matrix,
            status=ExamStatus(m.status),
            questions=[cls._question_to_entity(q) for q in m.questions],
            created_at=m.created_at,
        )

    async def create(self, exam: Exam) -> Exam:
        model = ExamModel(
            id=exam.id,
            creator_id=exam.creator_id,
            title=exam.title,
            status=exam.status.value,
            matrix_config={
                "total_questions": exam.matrix_config.total_questions,
                "mcq_count": exam.matrix_config.mcq_count,
                "essay_count": exam.matrix_config.essay_count,
                "difficulty_distribution": {
                    k.value: v for k, v in exam.matrix_config.difficulty_distribution.items()
                },
                "topics": exam.matrix_config.topics,
                "description": exam.description,
                "document_ids": [str(d) for d in exam.document_ids],
            },
            created_at=exam.created_at,
            questions=[
                QuestionModel(
                    id=q.id,
                    exam_id=exam.id,
                    chunk_id=q.chunk_id,
                    type=q.type.value,
                    payload=q.payload,
                    citation_text=q.citation_text,
                    page_num=q.page_num,
                    match_score=q.match_score,
                    order_index=q.order_index,
                )
                for q in exam.questions
            ],
        )
        self._session.add(model)
        await self._session.commit()
        return exam

    async def get_by_id(self, exam_id: UUID) -> Exam | None:
        res = await self._session.execute(
            select(ExamModel)
            .options(selectinload(ExamModel.questions))
            .where(ExamModel.id == exam_id)
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_by_creator(self, creator_id: UUID) -> list[Exam]:
        res = await self._session.execute(
            select(ExamModel)
            .options(selectinload(ExamModel.questions))
            .where(ExamModel.creator_id == creator_id)
            .order_by(ExamModel.created_at.desc())
        )
        return [self._to_entity(m) for m in res.scalars().all()]

    async def update_question(self, question: Question) -> Question:
        res = await self._session.execute(
            select(QuestionModel).where(QuestionModel.id == question.id)
        )
        model = res.scalar_one()
        model.type = question.type.value
        model.payload = question.payload
        model.citation_text = question.citation_text
        model.page_num = question.page_num
        model.match_score = question.match_score
        model.chunk_id = question.chunk_id
        await self._session.commit()
        return self._question_to_entity(model)


class SQLAlchemyExamRoomRepository(ExamRoomRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_entity(m: ExamRoomModel) -> ExamRoom:
        return ExamRoom(
            id=m.id,
            exam_id=m.exam_id,
            room_code=m.room_code,
            title=m.title,
            duration_mins=m.duration_mins,
            shuffle_questions=m.shuffle_questions,
            show_answers_after=m.show_answers_after,
            is_open=m.is_open,
            expires_at=m.expires_at,
        )

    async def create(self, room: ExamRoom) -> ExamRoom:
        model = ExamRoomModel(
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
        self._session.add(model)
        await self._session.commit()
        return room

    async def get_by_id(self, room_id: UUID) -> ExamRoom | None:
        res = await self._session.execute(
            select(ExamRoomModel).where(ExamRoomModel.id == room_id)
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_code(self, room_code: str) -> ExamRoom | None:
        res = await self._session.execute(
            select(ExamRoomModel).where(ExamRoomModel.room_code == room_code)
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_by_creator(self, creator_id: UUID) -> list[ExamRoom]:
        res = await self._session.execute(
            select(ExamRoomModel)
            .join(ExamModel, ExamRoomModel.exam_id == ExamModel.id)
            .where(ExamModel.creator_id == creator_id)
            .order_by(ExamRoomModel.expires_at.desc())
        )
        return [self._to_entity(m) for m in res.scalars().all()]


class SQLAlchemySubmissionRepository(SubmissionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _answer_to_entity(m: SubmissionAnswerModel) -> SubmissionAnswer:
        return SubmissionAnswer(
            id=m.id,
            submission_id=m.submission_id,
            question_id=m.question_id,
            student_response=m.student_response,
            score=m.score,
            max_score=m.max_score,
            ai_feedback=m.ai_feedback,
            is_manually_adjusted=m.is_manually_adjusted,
        )

    @classmethod
    def _to_entity(cls, m: SubmissionModel) -> Submission:
        return Submission(
            id=m.id,
            room_id=m.room_id,
            student_id=m.student_id,
            status=SubmissionStatus(m.status),
            total_score=m.total_score,
            started_at=m.started_at,
            submitted_at=m.submitted_at,
            answers=[cls._answer_to_entity(a) for a in m.answers],
        )

    async def create(self, submission: Submission) -> Submission:
        model = SubmissionModel(
            id=submission.id,
            room_id=submission.room_id,
            student_id=submission.student_id,
            status=submission.status.value,
            total_score=submission.total_score,
            started_at=submission.started_at,
            submitted_at=submission.submitted_at,
            answers=[
                SubmissionAnswerModel(
                    id=a.id,
                    submission_id=submission.id,
                    question_id=a.question_id,
                    student_response=a.student_response,
                    score=a.score,
                    max_score=a.max_score,
                    ai_feedback=a.ai_feedback,
                    is_manually_adjusted=a.is_manually_adjusted,
                )
                for a in submission.answers
            ],
        )
        self._session.add(model)
        await self._session.commit()
        return submission

    async def get_by_id(self, submission_id: UUID) -> Submission | None:
        res = await self._session.execute(
            select(SubmissionModel)
            .options(selectinload(SubmissionModel.answers))
            .where(SubmissionModel.id == submission_id)
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_room_and_student(
        self, room_id: UUID, student_id: UUID
    ) -> Submission | None:
        res = await self._session.execute(
            select(SubmissionModel)
            .options(selectinload(SubmissionModel.answers))
            .where(
                SubmissionModel.room_id == room_id,
                SubmissionModel.student_id == student_id,
            )
        )
        model = res.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def update(self, submission: Submission) -> Submission:
        res = await self._session.execute(
            select(SubmissionModel)
            .options(selectinload(SubmissionModel.answers))
            .where(SubmissionModel.id == submission.id)
        )
        model = res.scalar_one()
        model.total_score = submission.total_score
        model.status = submission.status.value
        model.submitted_at = submission.submitted_at

        existing_by_qid = {a.question_id: a for a in model.answers}
        for ans in submission.answers:
            if ans.question_id in existing_by_qid:
                row = existing_by_qid[ans.question_id]
                row.student_response = ans.student_response
                row.score = ans.score
                row.max_score = ans.max_score
                row.ai_feedback = ans.ai_feedback
                row.is_manually_adjusted = ans.is_manually_adjusted
            else:
                model.answers.append(
                    SubmissionAnswerModel(
                        id=ans.id,
                        submission_id=submission.id,
                        question_id=ans.question_id,
                        student_response=ans.student_response,
                        score=ans.score,
                        max_score=ans.max_score,
                        ai_feedback=ans.ai_feedback,
                        is_manually_adjusted=ans.is_manually_adjusted,
                    )
                )

        await self._session.commit()
        return self._to_entity(model)

    async def list_by_room(self, room_id: UUID) -> list[Submission]:
        res = await self._session.execute(
            select(SubmissionModel)
            .options(selectinload(SubmissionModel.answers))
            .where(SubmissionModel.room_id == room_id)
        )
        return [self._to_entity(m) for m in res.scalars().all()]


class SQLAlchemyTelemetryRepository(TelemetryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, entry: AITelemetryLog) -> AITelemetryLog:
        model = AITelemetryLogModel(
            id=entry.id,
            task_type=entry.task_type.value,
            model_name=entry.model_name,
            latency_ms=entry.latency_ms,
            tokens_used=entry.tokens_used,
            is_success=entry.is_success,
            created_at=entry.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return entry

    async def count_all(self) -> int:
        res = await self._session.execute(select(func.count()).select_from(AITelemetryLogModel))
        return int(res.scalar_one() or 0)


class DatabaseTelemetryLogger(TelemetryLogger):
    def __init__(self, repo: TelemetryRepository) -> None:
        self._repo = repo

    async def log(
        self,
        task_type: str,
        model_name: str,
        latency_ms: int,
        tokens_used: int = 0,
        is_success: bool = True,
    ) -> None:
        await self._repo.create(
            AITelemetryLog(
                task_type=TelemetryTaskType(task_type),
                model_name=model_name,
                latency_ms=latency_ms,
                tokens_used=tokens_used,
                is_success=is_success,
            )
        )
