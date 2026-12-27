from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.database import get_session
from app.documents import WorkspaceNotFoundError, store_document
from app.embeddings import EmbeddingProvider, get_embedding_provider
from app.hybrid import hybrid_search, lexical_search
from app.models import Document, DocumentChunk, Workspace
from app.reranking import TEIReranker
from app.retrieval import search_chunks
from app.storage import DocumentStorage, LocalDocumentStorage

router = APIRouter()


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class ChunkResponse(BaseModel):
    id: UUID
    document_id: UUID
    page_number: int
    chunk_index: int
    content: str


class DocumentResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    filename: str
    status: str
    created_at: datetime
    error_message: str | None = None


def get_storage() -> DocumentStorage:
    return LocalDocumentStorage(settings.storage_root)


SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[DocumentStorage, Depends(get_storage)]


@router.get("/workspaces", response_model=list[WorkspaceResponse])
def list_workspaces(session: SessionDep) -> list[Workspace]:
    return list(session.scalars(select(Workspace).order_by(Workspace.created_at, Workspace.id)))


@router.get("/workspaces/{workspace_id}/documents", response_model=list[DocumentResponse])
def list_documents(workspace_id: UUID, session: SessionDep) -> list[Document]:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return list(
        session.scalars(
            select(Document)
            .where(Document.workspace_id == workspace_id)
            .order_by(Document.created_at, Document.id)
        )
    )


@router.get(
    "/workspaces/{workspace_id}/documents/{document_id}/chunks",
    response_model=list[ChunkResponse],
)
def list_chunks(workspace_id: UUID, document_id: UUID, session: SessionDep) -> list[DocumentChunk]:
    document = session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return list(
        session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
    )


@router.post("/workspaces", status_code=201, response_model=WorkspaceResponse)
def create_workspace(payload: WorkspaceCreate, session: SessionDep) -> WorkspaceResponse:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Workspace name cannot be blank")
    workspace = Workspace(name=name)
    session.add(workspace)
    session.commit()
    return WorkspaceResponse(id=workspace.id, name=workspace.name, created_at=workspace.created_at)


@router.post(
    "/workspaces/{workspace_id}/documents", status_code=201, response_model=DocumentResponse
)
async def upload_document(
    workspace_id: UUID,
    request: Request,
    session: SessionDep,
    storage: StorageDep,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
) -> DocumentResponse:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/pdf":
        raise HTTPException(status_code=415, detail="Expected application/pdf")
    if not filename.lower().endswith(".pdf") or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=422, detail="Expected a PDF filename")

    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > settings.max_pdf_bytes:
            raise HTTPException(status_code=413, detail="PDF exceeds upload size limit")
        content.extend(chunk)
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=422, detail="Invalid PDF header")

    try:
        document = await run_in_threadpool(
            store_document, session, storage, workspace_id, filename, bytes(content)
        )
    except WorkspaceNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Workspace not found") from exc
    return DocumentResponse(
        id=document.id,
        workspace_id=document.workspace_id,
        filename=document.filename,
        status=document.status,
        created_at=document.created_at,
    )


@router.get("/workspaces/{workspace_id}/documents/{document_id}", response_model=DocumentResponse)
def get_document(workspace_id: UUID, document_id: UUID, session: SessionDep) -> DocumentResponse:
    document = session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse(
        id=document.id,
        workspace_id=document.workspace_id,
        filename=document.filename,
        status=document.status,
        created_at=document.created_at,
        error_message=document.error_message,
    )


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=50)


class SearchHit(BaseModel):
    id: UUID
    document_id: UUID
    filename: str
    page_number: int
    chunk_index: int
    content: str
    distance: float


@router.post("/workspaces/{workspace_id}/search", response_model=list[SearchHit])
def semantic_search(
    workspace_id: UUID,
    payload: SearchRequest,
    session: SessionDep,
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> list[SearchHit]:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be blank")
    try:
        return [
            SearchHit(**row)
            for row in search_chunks(session, workspace_id, query, payload.limit, provider)
        ]
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Embedding search unavailable") from exc


class HybridSearchRequest(SearchRequest):
    mode: str = Field(default="hybrid", pattern="^(lexical|hybrid)$")
    rerank: bool = False


class HybridHit(BaseModel):
    id: UUID
    document_id: UUID
    filename: str
    page_number: int
    chunk_index: int
    content: str
    distance: float | None = None
    lexical_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None


@router.post("/workspaces/{workspace_id}/search/hybrid", response_model=list[HybridHit])
def search_hybrid(
    workspace_id: UUID,
    payload: HybridSearchRequest,
    session: SessionDep,
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> list[HybridHit]:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be blank")
    if payload.rerank and (payload.mode != "hybrid" or not settings.reranker_base_url):
        raise HTTPException(
            status_code=422, detail="Reranking requires hybrid mode and configuration"
        )
    try:
        if payload.mode == "lexical":
            rows = lexical_search(session, workspace_id, query, payload.limit)
        else:
            reranker = TEIReranker(settings.reranker_base_url) if payload.rerank else None
            rows = hybrid_search(session, workspace_id, query, payload.limit, provider, reranker)
        return [HybridHit(**row) for row in rows]
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Retrieval unavailable") from exc
