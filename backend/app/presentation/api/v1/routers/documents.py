"""Documents Router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile

from app.application.dtos import DocumentChunkDTO, DocumentDTO
from app.application.use_cases.documents import DeleteDocument, ValidateAndUploadDocument
from app.domain.entities import User
from app.domain.exceptions import EntityNotFoundError, ForbiddenError
from app.domain.value_objects import Role
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.parsers.document_parser import CompositeDocumentParser
from app.infrastructure.persistence.repositories import SQLAlchemyDocumentRepository
from app.infrastructure.search.hybrid_search import PostgresHybridSearchRepository
from app.infrastructure.workers.celery_app import CeleryTaskQueue
from app.presentation.dependencies import (
    get_document_parser,
    get_document_repo,
    get_search_repo,
    get_task_queue,
    require_roles,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentDTO, status_code=201)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    doc_repo: Annotated[SQLAlchemyDocumentRepository, Depends(get_document_repo)],
    task_queue: Annotated[CeleryTaskQueue, Depends(get_task_queue)],
    parser: Annotated[CompositeDocumentParser, Depends(get_document_parser)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentDTO:
    raw_bytes = await file.read()
    use_case = ValidateAndUploadDocument(
        doc_repo=doc_repo,
        task_queue=task_queue,
        parser=parser,
        upload_dir=settings.upload_dir,
        max_size_bytes=min(settings.max_upload_size_mb, 20) * 1024 * 1024,
    )
    return await use_case.execute(
        owner_id=current_user.id,
        filename=file.filename or "document.pdf",
        content_type=file.content_type or "application/octet-stream",
        content=raw_bytes,
    )


@router.get("", response_model=list[DocumentDTO])
async def list_documents(
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    doc_repo: Annotated[SQLAlchemyDocumentRepository, Depends(get_document_repo)],
) -> list[DocumentDTO]:
    docs = (
        await doc_repo.list_all()
        if current_user.role == Role.ADMIN
        else await doc_repo.list_by_owner(current_user.id)
    )
    return [DocumentDTO.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentDTO)
async def get_document(
    document_id: UUID,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    doc_repo: Annotated[SQLAlchemyDocumentRepository, Depends(get_document_repo)],
) -> DocumentDTO:
    doc = await doc_repo.get_by_id(document_id)
    if doc is None:
        raise EntityNotFoundError("Document", str(document_id))
    if current_user.role != Role.ADMIN and doc.owner_id != current_user.id:
        raise ForbiddenError("You can only view your own documents.")
    return DocumentDTO.model_validate(doc)


@router.get("/{document_id}/chunks", response_model=list[DocumentChunkDTO])
async def get_document_chunks(
    document_id: UUID,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    doc_repo: Annotated[SQLAlchemyDocumentRepository, Depends(get_document_repo)],
    search_repo: Annotated[PostgresHybridSearchRepository, Depends(get_search_repo)],
) -> list[DocumentChunkDTO]:
    doc = await doc_repo.get_by_id(document_id)
    if doc is None:
        raise EntityNotFoundError("Document", str(document_id))
    if current_user.role != Role.ADMIN and doc.owner_id != current_user.id:
        raise ForbiddenError("You can only inspect your own documents.")
    chunks = await search_repo.get_chunks_by_document(document_id)
    return [DocumentChunkDTO.model_validate(c) for c in chunks]


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    current_user: Annotated[User, Depends(require_roles(Role.CREATOR, Role.ADMIN))],
    doc_repo: Annotated[SQLAlchemyDocumentRepository, Depends(get_document_repo)],
    search_repo: Annotated[PostgresHybridSearchRepository, Depends(get_search_repo)],
) -> None:
    await DeleteDocument(doc_repo, search_repo).execute(
        document_id=document_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
    )
