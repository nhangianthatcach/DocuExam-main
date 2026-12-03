"""Unit tests for Domain & Application Use Cases with mocked interfaces."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.application.dtos import (
    AnswerInputDTO,
    AutoSaveAnswerRequest,
    BenchmarkRequest,
    GenerateExamRequest,
    LoginRequest,
    MatrixConfigDTO,
    RegenerateQuestionRequest,
    RegisterRequest,
    SubmitExamRequest,
)
from app.application.use_cases.analytics import GetRoomStatistics, RunBenchmarkComparison
from app.application.use_cases.auth import LoginUser, RegisterUser
from app.application.use_cases.exams import GenerateExamWithRAG, RegenerateQuestion
from app.application.use_cases.rooms import AutoSaveAnswer, JoinExamRoom, SubmitAndGradeExam
from app.domain.entities import DocumentChunk, Exam, ExamRoom, Question, Submission, User
from app.domain.exceptions import DuplicateEmailError, RoomClosedError, RoomExpiredError
from app.domain.repositories import (
    ExamRepository,
    ExamRoomRepository,
    HybridSearchHit,
    HybridSearchRepository,
    SubmissionRepository,
    UserRepository,
)
from app.domain.services import (
    EmbeddingGateway,
    EssayGradingResult,
    GeneratedQuestionDraft,
    LLMGateway,
    PasswordHasher,
    TokenService,
)
from app.domain.value_objects import DifficultyLevel, MatrixConfig, QuestionType, Role
from app.infrastructure.ai.gemini_gateway import RapidFuzzCitationVerifier


class InMemoryUserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict = {}

    async def get_by_id(self, user_id):
        return self.users.get(user_id)

    async def get_by_email(self, email: str):
        return next((u for u in self.users.values() if u.email == email), None)

    async def create(self, user: User) -> User:
        self.users[user.id] = user
        return user

    async def list_all(self, limit: int = 100, offset: int = 0):
        return list(self.users.values())[offset : offset + limit]


class FakeHasher(PasswordHasher):
    def hash(self, plain_password: str) -> str:
        return f"hashed:{plain_password}"

    def verify(self, plain_password: str, hashed_password: str) -> bool:
        return hashed_password == f"hashed:{plain_password}"


class FakeTokenService(TokenService):
    def create_access_token(self, user_id, role: Role) -> str:
        return f"token:{user_id}:{role.value}"

    def decode_access_token(self, token: str):
        _, uid, role = token.split(":")
        return uid, Role(role)


class FakeSearchRepo(HybridSearchRepository):
    def __init__(self, chunks: list[DocumentChunk]) -> None:
        self._chunks = chunks

    async def save_chunks(self, chunks):
        self._chunks.extend(chunks)

    async def get_chunks_by_document(self, document_id):
        return [c for c in self._chunks if c.doc_id == document_id]

    async def delete_chunks_by_document(self, document_id):
        self._chunks = [c for c in self._chunks if c.doc_id != document_id]

    async def hybrid_search(self, document_ids, query, query_embedding, top_k=10, rrf_k=60):
        return [
            HybridSearchHit(chunk=c, vector_rank=i + 1, fts_rank=i + 1, rrf_score=0.032787)
            for i, c in enumerate(self._chunks[:top_k])
        ]


class FakeExamRepo(ExamRepository):
    def __init__(self) -> None:
        self.exams: dict = {}

    async def create(self, exam: Exam) -> Exam:
        self.exams[exam.id] = exam
        return exam

    async def get_by_id(self, exam_id):
        return self.exams.get(exam_id)

    async def list_by_creator(self, creator_id):
        return [e for e in self.exams.values() if e.creator_id == creator_id]

    async def update_question(self, question: Question) -> Question:
        exam = self.exams.get(question.exam_id)
        if exam:
            exam.questions = [question if q.id == question.id else q for q in exam.questions]
        return question


class FakeEmbeddingGateway(EmbeddingGateway):
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 768 for _ in texts]

    async def embed_query(self, query: str) -> list[float]:
        return [0.1] * 768


class FakeLLMGateway(LLMGateway):
    async def generate_exam_questions(self, chunks, matrix):
        return [
            GeneratedQuestionDraft(
                question_type=QuestionType.MCQ,
                difficulty=DifficultyLevel.EASY,
                prompt="What does Hybrid RAG combine?",
                options=["Vector + FTS", "SQL + NoSQL", "CNN + RNN", "None"],
                correct_answer="Vector + FTS",
                rubric="",
                max_score=1.0,
                source_quote="Hybrid RAG combines vector similarity with full-text search",
            )
        ]

    async def regenerate_question(self, chunks, existing_question, instruction=""):
        return GeneratedQuestionDraft(
            question_type=existing_question.type,
            difficulty=DifficultyLevel.MEDIUM,
            prompt="How does Hybrid RAG merge search results?",
            options=["Reciprocal Rank Fusion", "K-Means", "PCA", "None"],
            correct_answer="Reciprocal Rank Fusion",
            rubric="",
            max_score=1.0,
            source_quote="Hybrid RAG combines vector similarity with full-text search using RRF",
        )

    async def grade_short_essay(self, question_prompt, rubric, correct_answer, student_answer, max_score):
        return EssayGradingResult(score=max_score * 0.8, feedback="Good explanation of key concepts.")


class FakeRoomRepo(ExamRoomRepository):
    def __init__(self, rooms: list[ExamRoom]) -> None:
        self.rooms = {r.id: r for r in rooms}

    async def create(self, room: ExamRoom) -> ExamRoom:
        self.rooms[room.id] = room
        return room

    async def get_by_id(self, room_id):
        return self.rooms.get(room_id)

    async def get_by_code(self, room_code: str):
        return next((r for r in self.rooms.values() if r.room_code == room_code), None)

    async def list_by_creator(self, creator_id):
        return list(self.rooms.values())


class FakeSubmissionRepo(SubmissionRepository):
    def __init__(self) -> None:
        self.subs: dict = {}

    async def create(self, submission: Submission) -> Submission:
        self.subs[submission.id] = submission
        return submission

    async def get_by_id(self, submission_id):
        return self.subs.get(submission_id)

    async def get_by_room_and_student(self, room_id, student_id):
        return next(
            (s for s in self.subs.values() if s.room_id == room_id and s.student_id == student_id),
            None,
        )

    async def update(self, submission: Submission) -> Submission:
        self.subs[submission.id] = submission
        return submission

    async def list_by_room(self, room_id):
        return [s for s in self.subs.values() if s.room_id == room_id]


@pytest.mark.asyncio
async def test_register_and_login_user() -> None:
    repo = InMemoryUserRepo()
    hasher = FakeHasher()
    tokens = FakeTokenService()

    reg = RegisterUser(repo, hasher, tokens)
    res = await reg.execute(
        RegisterRequest(email="prof@docuexam.ai", full_name="Prof A", password="secret123", role=Role.CREATOR)
    )
    assert res.user.email == "prof@docuexam.ai"
    assert res.user.role == Role.CREATOR
    assert res.access_token.startswith("token:")

    with pytest.raises(DuplicateEmailError):
        await reg.execute(
            RegisterRequest(email="prof@docuexam.ai", full_name="Prof A", password="secret123", role=Role.CREATOR)
        )

    login = LoginUser(repo, hasher, tokens)
    login_res = await login.execute(LoginRequest(email="prof@docuexam.ai", password="secret123"))
    assert login_res.user.id == res.user.id


@pytest.mark.asyncio
async def test_generate_and_regenerate_exam_verifies_citation() -> None:
    doc_id = uuid4()
    creator_id = uuid4()
    chunk = DocumentChunk(
        doc_id=doc_id,
        chunk_index=0,
        page_num=2,
        content="In modern retrieval systems, Hybrid RAG combines vector similarity with full-text search using RRF.",
    )
    exam_repo = FakeExamRepo()
    search_repo = FakeSearchRepo([chunk])
    emb_gw = FakeEmbeddingGateway()
    llm_gw = FakeLLMGateway()
    verifier = RapidFuzzCitationVerifier()

    use_case = GenerateExamWithRAG(
        search_repo=search_repo,
        exam_repo=exam_repo,
        embedding_gateway=emb_gw,
        llm_gateway=llm_gw,
        citation_verifier=verifier,
    )
    exam = await use_case.execute(
        creator_id=creator_id,
        request=GenerateExamRequest(
            title="RAG Midterm",
            document_ids=[doc_id],
            matrix=MatrixConfigDTO(total_questions=1, mcq_count=1, essay_count=0),
        ),
    )
    assert len(exam.questions) == 1
    q = exam.questions[0]
    assert q.is_verified is True
    assert q.match_score >= 90.0
    assert q.page_num == 2
    assert q.chunk_id == chunk.id

    regen_uc = RegenerateQuestion(exam_repo, search_repo, emb_gw, llm_gw, verifier)
    updated_q = await regen_uc.execute(
        exam_id=exam.id,
        question_id=q.id,
        actor_id=creator_id,
        actor_role=Role.CREATOR,
        request=RegenerateQuestionRequest(instruction="Focus on RRF"),
    )
    assert updated_q.prompt == "How does Hybrid RAG merge search results?"
    assert updated_q.is_verified is True


@pytest.mark.asyncio
async def test_room_expired_closed_autosave_grading_and_stats() -> None:
    now = datetime.now(UTC)
    exam_id = uuid4()
    q_mcq = Question(
        exam_id=exam_id,
        type=QuestionType.MCQ,
        payload={
            "difficulty": DifficultyLevel.EASY.value,
            "prompt": "2+2?",
            "options": ["3", "4"],
            "correct_answer": "4",
            "rubric": "",
            "max_score": 2.0,
        },
        order_index=0,
    )
    q_essay = Question(
        exam_id=exam_id,
        type=QuestionType.SHORT_ESSAY,
        payload={
            "difficulty": DifficultyLevel.MEDIUM.value,
            "prompt": "Explain RRF.",
            "options": [],
            "correct_answer": "Combines ranked lists.",
            "rubric": "Mention reciprocal rank.",
            "max_score": 5.0,
        },
        order_index=1,
    )
    exam = Exam(
        id=exam_id,
        creator_id=uuid4(),
        title="Quiz",
        document_ids=[uuid4()],
        matrix_config=MatrixConfig(total_questions=2, mcq_count=1, essay_count=1),
        questions=[q_mcq, q_essay],
    )
    exam_repo = FakeExamRepo()
    await exam_repo.create(exam)

    expired_room = ExamRoom(
        exam_id=exam_id,
        room_code="EXP123",
        title="Expired Room",
        duration_mins=30,
        expires_at=now - timedelta(hours=1),
        is_open=True,
    )
    closed_room = ExamRoom(
        exam_id=exam_id,
        room_code="CLS123",
        title="Closed Room",
        duration_mins=30,
        expires_at=now + timedelta(hours=1),
        is_open=False,
    )
    active_room = ExamRoom(
        exam_id=exam_id,
        room_code="ACT123",
        title="Active Room",
        duration_mins=30,
        expires_at=now + timedelta(minutes=50),
        is_open=True,
    )
    room_repo = FakeRoomRepo([expired_room, closed_room, active_room])
    sub_repo = FakeSubmissionRepo()

    join_uc = JoinExamRoom(room_repo, exam_repo, sub_repo)
    with pytest.raises(RoomExpiredError):
        await join_uc.execute("EXP123", uuid4())
    with pytest.raises(RoomClosedError):
        await join_uc.execute("CLS123", uuid4())

    student_id = uuid4()
    sub = await join_uc.execute("ACT123", student_id)

    autosave_uc = AutoSaveAnswer(sub_repo)
    saved = await autosave_uc.execute(
        sub.id,
        student_id,
        AutoSaveAnswerRequest(question_id=q_mcq.id, student_response="4"),
    )
    assert saved.answers[0].student_response == "4"

    grade_uc = SubmitAndGradeExam(sub_repo, room_repo, exam_repo, FakeLLMGateway())
    graded = await grade_uc.execute(
        sub.id,
        student_id,
        SubmitExamRequest(
            answers=[
                AnswerInputDTO(question_id=q_mcq.id, student_response="4"),
                AnswerInputDTO(question_id=q_essay.id, student_response="RRF fuses ranks."),
            ]
        ),
    )
    assert graded.total_score == 6.0
    assert graded.max_total_score == 7.0

    stats_uc = GetRoomStatistics(room_repo, sub_repo)
    stats = await stats_uc.execute(active_room.id)
    assert stats.total_submissions == 1
    assert stats.average_score == 6.0

    bench_uc = RunBenchmarkComparison(FakeSearchRepo([
        DocumentChunk(doc_id=uuid4(), page_num=1, chunk_index=0, content="RRF benchmark chunk.")
    ]), FakeEmbeddingGateway())
    bench = await bench_uc.execute(
        BenchmarkRequest(document_ids=[uuid4()], query="RRF", top_k=5)
    )
    assert len(bench.hits) == 1
    assert bench.hits[0].page_num == 1
