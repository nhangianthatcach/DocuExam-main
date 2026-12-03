"""End-to-End API Flow Integration Tests covering RBAC, Documents, Exams, Rooms, Analytics, and Admin."""

import tempfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID

import pytest
from docx import Document as DocxDocument
from httpx import ASGITransport, AsyncClient

from app.domain.entities import (
    AITelemetryLog,
    Document,
    DocumentChunk,
    Exam,
    ExamRoom,
    Question,
    Submission,
    User,
)
from app.domain.repositories import (
    DocumentRepository,
    ExamRepository,
    ExamRoomRepository,
    HybridSearchHit,
    HybridSearchRepository,
    SubmissionRepository,
    TelemetryRepository,
    UserRepository,
)
from app.domain.services import (
    EmbeddingGateway,
    EssayGradingResult,
    GeneratedQuestionDraft,
    LLMGateway,
    TaskQueue,
)
from app.domain.value_objects import (
    DifficultyLevel,
    DocumentStatus,
    QuestionType,
)
from app.infrastructure.config import Settings
from app.infrastructure.persistence.repositories import DatabaseTelemetryLogger
from app.main import app
from app.presentation.dependencies import (
    get_document_repo,
    get_embedding_gateway,
    get_exam_repo,
    get_llm_gateway,
    get_room_repo,
    get_search_repo,
    get_settings,
    get_submission_repo,
    get_task_queue,
    get_telemetry_logger,
    get_telemetry_repo,
    get_user_repo,
)


class MemUserRepo(UserRepository):
    def __init__(self) -> None:
        self.items: dict[UUID, User] = {}

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.items.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.items.values() if u.email == email), None)

    async def create(self, user: User) -> User:
        self.items[user.id] = user
        return user

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[User]:
        return list(self.items.values())[offset : offset + limit]


class MemDocRepo(DocumentRepository):
    def __init__(self) -> None:
        self.items: dict[UUID, Document] = {}

    async def get_by_id(self, document_id: UUID) -> Document | None:
        return self.items.get(document_id)

    async def get_by_hash(self, owner_id: UUID, file_hash: str) -> Document | None:
        return next(
            (d for d in self.items.values() if d.owner_id == owner_id and d.file_hash == file_hash),
            None,
        )

    async def list_by_owner(self, owner_id: UUID) -> list[Document]:
        return [d for d in self.items.values() if d.owner_id == owner_id]

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Document]:
        return list(self.items.values())[offset : offset + limit]

    async def create(self, document: Document) -> Document:
        self.items[document.id] = document
        return document

    async def update(self, document: Document) -> Document:
        self.items[document.id] = document
        return document

    async def delete(self, document_id: UUID) -> None:
        self.items.pop(document_id, None)


class MemSearchRepo(HybridSearchRepository):
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []

    async def save_chunks(self, chunks: list[DocumentChunk]) -> None:
        self.chunks.extend(chunks)

    async def get_chunks_by_document(self, document_id: UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.doc_id == document_id]

    async def delete_chunks_by_document(self, document_id: UUID) -> None:
        self.chunks = [c for c in self.chunks if c.doc_id != document_id]

    async def hybrid_search(self, document_ids, query, query_embedding, top_k=10, rrf_k=60):
        matching = [c for c in self.chunks if c.doc_id in document_ids]
        return [
            HybridSearchHit(
                chunk=c,
                vector_rank=idx + 1,
                fts_rank=idx + 1,
                rrf_score=2.0 / (rrf_k + idx + 1),
            )
            for idx, c in enumerate(matching[:top_k])
        ]


class MemExamRepo(ExamRepository):
    def __init__(self) -> None:
        self.items: dict[UUID, Exam] = {}

    async def create(self, exam: Exam) -> Exam:
        self.items[exam.id] = exam
        return exam

    async def get_by_id(self, exam_id: UUID) -> Exam | None:
        return self.items.get(exam_id)

    async def list_by_creator(self, creator_id: UUID) -> list[Exam]:
        return [e for e in self.items.values() if e.creator_id == creator_id]

    async def update_question(self, question: Question) -> Question:
        exam = self.items.get(question.exam_id)
        if exam:
            exam.questions = [question if q.id == question.id else q for q in exam.questions]
        return question


class MemRoomRepo(ExamRoomRepository):
    def __init__(self, exam_repo: MemExamRepo) -> None:
        self.items: dict[UUID, ExamRoom] = {}
        self._exam_repo = exam_repo

    async def create(self, room: ExamRoom) -> ExamRoom:
        self.items[room.id] = room
        return room

    async def get_by_id(self, room_id: UUID) -> ExamRoom | None:
        return self.items.get(room_id)

    async def get_by_code(self, room_code: str) -> ExamRoom | None:
        return next((r for r in self.items.values() if r.room_code == room_code), None)

    async def list_by_creator(self, creator_id: UUID) -> list[ExamRoom]:
        out = []
        for r in self.items.values():
            ex = self._exam_repo.items.get(r.exam_id)
            if ex and ex.creator_id == creator_id:
                out.append(r)
        return out


class MemSubRepo(SubmissionRepository):
    def __init__(self) -> None:
        self.items: dict[UUID, Submission] = {}

    async def create(self, submission: Submission) -> Submission:
        self.items[submission.id] = submission
        return submission

    async def get_by_id(self, submission_id: UUID) -> Submission | None:
        return self.items.get(submission_id)

    async def get_by_room_and_student(self, room_id: UUID, student_id: UUID) -> Submission | None:
        return next(
            (s for s in self.items.values() if s.room_id == room_id and s.student_id == student_id),
            None,
        )

    async def update(self, submission: Submission) -> Submission:
        self.items[submission.id] = submission
        return submission

    async def list_by_room(self, room_id: UUID) -> list[Submission]:
        return [s for s in self.items.values() if s.room_id == room_id]


class MemTelemetryRepo(TelemetryRepository):
    def __init__(self) -> None:
        self.items: list[AITelemetryLog] = []

    async def create(self, entry: AITelemetryLog) -> AITelemetryLog:
        self.items.append(entry)
        return entry

    async def count_all(self) -> int:
        return len(self.items)


class StubQueue(TaskQueue):
    def __init__(self) -> None:
        self.enqueued: list[UUID] = []

    def enqueue_document_processing(self, document_id: UUID) -> None:
        self.enqueued.append(document_id)


class StubEmbGateway(EmbeddingGateway):
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.2] * 768 for _ in texts]

    async def embed_query(self, query: str) -> list[float]:
        return [0.2] * 768


class StubLLMGateway(LLMGateway):
    async def generate_exam_questions(self, chunks, matrix):
        return [
            GeneratedQuestionDraft(
                question_type=QuestionType.MCQ,
                difficulty=DifficultyLevel.EASY,
                prompt="Which algorithm merges vector and FTS ranks?",
                options=["RRF", "DFS", "BFS", "PCA"],
                correct_answer="RRF",
                rubric="",
                max_score=2.0,
                source_quote="Hybrid RAG uses Reciprocal Rank Fusion",
            ),
            GeneratedQuestionDraft(
                question_type=QuestionType.SHORT_ESSAY,
                difficulty=DifficultyLevel.MEDIUM,
                prompt="Explain Clean Architecture dependency direction.",
                options=[],
                correct_answer="Dependencies point inward toward the domain layer.",
                rubric="Mention domain independence and inward dependencies.",
                max_score=4.0,
                source_quote="Clean Architecture enforces inward dependency direction",
            ),
        ]

    async def regenerate_question(self, chunks, existing_question, instruction=""):
        return GeneratedQuestionDraft(
            question_type=existing_question.type,
            difficulty=DifficultyLevel.HARD,
            prompt="Why does RRF avoid score normalization?",
            options=["It fuses ranks", "It uses L2 norm", "It drops FTS", "None"],
            correct_answer="It fuses ranks",
            rubric="",
            max_score=2.0,
            source_quote="Hybrid RAG uses Reciprocal Rank Fusion",
        )

    async def grade_short_essay(self, question_prompt, rubric, correct_answer, student_answer, max_score):
        return EssayGradingResult(score=3.5, feedback="Clear explanation of inward dependencies.")


def _make_sample_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_paragraph("Hybrid RAG uses Reciprocal Rank Fusion across pgvector and FTS.")
    doc.add_paragraph("Clean Architecture enforces inward dependency direction toward domain entities.")
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_full_end_to_end_api_flows() -> None:
    user_repo = MemUserRepo()
    doc_repo = MemDocRepo()
    search_repo = MemSearchRepo()
    exam_repo = MemExamRepo()
    room_repo = MemRoomRepo(exam_repo)
    sub_repo = MemSubRepo()
    tel_repo = MemTelemetryRepo()
    tel_logger = DatabaseTelemetryLogger(tel_repo)
    queue = StubQueue()

    with tempfile.TemporaryDirectory() as tmp_dir:
        test_settings = Settings(upload_dir=tmp_dir, jwt_secret_key="test-secret-key-32-chars-minimum")
        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_user_repo] = lambda: user_repo
        app.dependency_overrides[get_document_repo] = lambda: doc_repo
        app.dependency_overrides[get_search_repo] = lambda: search_repo
        app.dependency_overrides[get_exam_repo] = lambda: exam_repo
        app.dependency_overrides[get_room_repo] = lambda: room_repo
        app.dependency_overrides[get_submission_repo] = lambda: sub_repo
        app.dependency_overrides[get_telemetry_repo] = lambda: tel_repo
        app.dependency_overrides[get_telemetry_logger] = lambda: tel_logger
        app.dependency_overrides[get_task_queue] = lambda: queue
        app.dependency_overrides[get_embedding_gateway] = lambda: StubEmbGateway()
        app.dependency_overrides[get_llm_gateway] = lambda: StubLLMGateway()

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Register ADMIN, CREATOR, STUDENT & verify JWT + RBAC
                r_admin = await client.post(
                    "/api/v1/auth/register",
                    json={"email": "admin@ptit.edu.vn", "full_name": "Admin", "password": "secret123", "role": "ADMIN"},
                )
                assert r_admin.status_code == 201
                admin_token = r_admin.json()["access_token"]

                r_creator = await client.post(
                    "/api/v1/auth/register",
                    json={"email": "creator@ptit.edu.vn", "full_name": "Creator", "password": "secret123", "role": "CREATOR"},
                )
                assert r_creator.status_code == 201
                creator_token = r_creator.json()["access_token"]

                r_student = await client.post(
                    "/api/v1/auth/register",
                    json={"email": "student@ptit.edu.vn", "full_name": "Student", "password": "secret123", "role": "STUDENT"},
                )
                assert r_student.status_code == 201
                student_token = r_student.json()["access_token"]

                # RBAC: STUDENT must be forbidden from documents, exams, analytics, and admin
                assert (await client.get("/api/v1/documents", headers={"Authorization": f"Bearer {student_token}"})).status_code == 403
                assert (await client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {creator_token}"})).status_code == 403

                # 2. Upload DOCX document & simulate Celery chunk completion
                docx_bytes = _make_sample_docx_bytes()
                r_up = await client.post(
                    "/api/v1/documents/upload",
                    headers={"Authorization": f"Bearer {creator_token}"},
                    files={"file": ("lecture.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                )
                assert r_up.status_code == 201
                doc_id = UUID(r_up.json()["id"])
                assert r_up.json()["status"] == "PROCESSING"
                assert len(queue.enqueued) == 1

                # Simulate worker finishing chunking + embedding
                doc_obj = await doc_repo.get_by_id(doc_id)
                assert doc_obj is not None
                doc_obj.status = DocumentStatus.READY
                doc_obj.page_count = 1
                await doc_repo.update(doc_obj)
                chunk = DocumentChunk(
                    doc_id=doc_id,
                    page_num=1,
                    chunk_index=0,
                    content="Hybrid RAG uses Reciprocal Rank Fusion. Clean Architecture enforces inward dependency direction.",
                    embedding=[0.2] * 768,
                )
                await search_repo.save_chunks([chunk])

                # STUDENT forbidden from inspecting chunks; CREATOR allowed
                assert (
                    await client.get(f"/api/v1/documents/{doc_id}/chunks", headers={"Authorization": f"Bearer {student_token}"})
                ).status_code == 403
                r_chunks = await client.get(
                    f"/api/v1/documents/{doc_id}/chunks",
                    headers={"Authorization": f"Bearer {creator_token}"},
                )
                assert r_chunks.status_code == 200
                assert len(r_chunks.json()) == 1

                # 3. Generate Exam with Hybrid RAG + Verify RapidFuzz citations + Regenerate + Export DOCX
                r_exam = await client.post(
                    "/api/v1/exams/generate",
                    headers={"Authorization": f"Bearer {creator_token}"},
                    json={
                        "title": "Software Engineering Midterm",
                        "description": "Clean Architecture & RAG",
                        "document_ids": [str(doc_id)],
                        "matrix": {"total_questions": 2, "mcq_count": 1, "essay_count": 1, "topics": ["Hybrid RAG"]},
                    },
                )
                assert r_exam.status_code == 201
                exam_json = r_exam.json()
                exam_id = exam_json["id"]
                assert len(exam_json["questions"]) == 2
                assert exam_json["questions"][0]["is_verified"] is True
                assert exam_json["questions"][0]["page_num"] == 1
                q1_id = exam_json["questions"][0]["id"]
                q2_id = exam_json["questions"][1]["id"]

                r_regen = await client.post(
                    f"/api/v1/exams/{exam_id}/questions/{q1_id}/regenerate",
                    headers={"Authorization": f"Bearer {creator_token}"},
                    json={"instruction": "Make it harder"},
                )
                assert r_regen.status_code == 200
                assert r_regen.json()["prompt"] == "Why does RRF avoid score normalization?"

                r_export = await client.get(
                    f"/api/v1/exams/{exam_id}/export?format=docx&include_answers=false",
                    headers={"Authorization": f"Bearer {creator_token}"},
                )
                assert r_export.status_code == 200
                assert len(r_export.content) > 500

                # 4. Exam Room: Create -> Student Join -> Fetch Exam (hidden answers) -> Autosave -> Submit & AI Grade
                expires_at = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
                r_room = await client.post(
                    "/api/v1/rooms",
                    headers={"Authorization": f"Bearer {creator_token}"},
                    json={"exam_id": exam_id, "title": "Room 101", "duration_mins": 45, "expires_at": expires_at},
                )
                assert r_room.status_code == 201
                room_data = r_room.json()
                room_id = room_data["id"]
                room_code = room_data["room_code"]
                assert len(room_code) == 6

                r_join = await client.post(
                    "/api/v1/rooms/join",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={"room_code": room_code},
                )
                assert r_join.status_code == 200
                sub_id = r_join.json()["id"]

                r_room_exam = await client.get(
                    f"/api/v1/rooms/{room_id}/exam",
                    headers={"Authorization": f"Bearer {student_token}"},
                )
                assert r_room_exam.status_code == 200
                for q in r_room_exam.json()["questions"]:
                    assert q["correct_answer"] == ""
                    assert q["rubric"] == ""

                r_auto = await client.put(
                    f"/api/v1/rooms/submissions/{sub_id}/autosave",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={"question_id": q1_id, "student_response": "It fuses ranks"},
                )
                assert r_auto.status_code == 200

                r_sub = await client.post(
                    f"/api/v1/rooms/submissions/{sub_id}/submit",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={
                        "answers": [
                            {"question_id": q1_id, "student_response": "It fuses ranks"},
                            {"question_id": q2_id, "student_response": "Dependencies point inward to domain."},
                        ]
                    },
                )
                assert r_sub.status_code == 200
                graded = r_sub.json()
                assert graded["status"] == "SUBMITTED"
                assert graded["total_score"] == 5.5  # 2.0 MCQ + 3.5 Essay

                # 5. Analytics, Benchmark & Admin Console
                r_stats = await client.get(
                    f"/api/v1/analytics/rooms/{room_id}",
                    headers={"Authorization": f"Bearer {creator_token}"},
                )
                assert r_stats.status_code == 200
                assert r_stats.json()["total_submissions"] == 1
                assert r_stats.json()["average_score"] == 5.5

                r_bench = await client.post(
                    "/api/v1/analytics/benchmark",
                    headers={"Authorization": f"Bearer {creator_token}"},
                    json={"document_ids": [str(doc_id)], "query": "Reciprocal Rank Fusion", "top_k": 5},
                )
                assert r_bench.status_code == 200
                assert r_bench.json()["hits"][0]["page_num"] == 1

                r_users = await client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {admin_token}"})
                assert r_users.status_code == 200
                assert len(r_users.json()) == 3

                r_tel = await client.get("/api/v1/admin/telemetry", headers={"Authorization": f"Bearer {admin_token}"})
                assert r_tel.status_code == 200
                tel = r_tel.json()
                assert tel["total_users"] == 3
                assert tel["ready_documents"] == 1
                assert tel["total_telemetry_logs"] >= 3
        finally:
            app.dependency_overrides.clear()
