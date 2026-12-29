import logging
from datetime import datetime
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.answers import generate_answer
from app.config import settings
from app.database import get_session
from app.documents import WorkspaceNotFoundError, store_document
from app.embeddings import EmbeddingProvider, get_embedding_provider
from app.grounding import build_sources
from app.hybrid import hybrid_search, lexical_search
from app.llm import LLMProvider, get_llm_provider
from app.models import (
    Conversation,
    ConversationMessage,
    Document,
    DocumentChunk,
    Workspace,
)
from app.reranking import TEIReranker
from app.retrieval import search_chunks
from app.storage import DocumentStorage, get_document_storage

logger = logging.getLogger(__name__)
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
    return get_document_storage()


SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[DocumentStorage, Depends(get_storage)]


def validate_document_filter(
    session: Session, workspace_id: UUID, document_id: UUID | None
) -> None:
    if document_id is None:
        return
    document = session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.status != "completed":
        raise HTTPException(status_code=409, detail="Document is not ready for questions")


@router.get("/workspaces", response_model=list[WorkspaceResponse])
def list_workspaces(request: Request, session: SessionDep) -> list[Workspace]:
    statement = select(Workspace).order_by(Workspace.created_at, Workspace.id)
    user_id = getattr(request.state, "user_id", None)
    if settings.auth_enabled:
        statement = statement.where(Workspace.user_id == user_id)
    return list(session.scalars(statement))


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
def create_workspace(
    payload: WorkspaceCreate, request: Request, session: SessionDep
) -> WorkspaceResponse:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Workspace name cannot be blank")
    user_id = getattr(request.state, "user_id", None)
    workspace = Workspace(name=name, user_id=user_id if settings.auth_enabled else None)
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


@router.get("/workspaces/{workspace_id}/documents/{document_id}/file")
def open_document_file(
    workspace_id: UUID,
    document_id: UUID,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    document = session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.status != "completed":
        raise HTTPException(status_code=409, detail="Document is not ready to open")

    try:
        content = storage.read(document.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Original PDF file not found") from exc

    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(document.filename)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/workspaces/{workspace_id}/documents/{document_id}",
    status_code=204,
    response_class=Response,
)
def delete_document(
    workspace_id: UUID,
    document_id: UUID,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    document = session.scalar(
        select(Document)
        .where(Document.id == document_id, Document.workspace_id == workspace_id)
        .with_for_update()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.status in {"pending", "processing"}:
        raise HTTPException(
            status_code=409,
            detail="This document is queued or being processed. Try deleting it again when processing finishes.",
        )

    storage_key = document.storage_key
    session.delete(document)
    session.commit()
    try:
        storage.delete(storage_key)
    except Exception:
        logger.exception("Could not remove original file for deleted document %s", document_id)
    return Response(status_code=204)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=50)
    document_id: UUID | None = None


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
    validate_document_filter(session, workspace_id, payload.document_id)
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be blank")
    try:
        return [
            SearchHit(**row)
            for row in search_chunks(
                session, workspace_id, query, payload.limit, provider, payload.document_id
            )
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
    validate_document_filter(session, workspace_id, payload.document_id)
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be blank")
    if payload.rerank and (payload.mode != "hybrid" or not settings.reranker_base_url):
        raise HTTPException(
            status_code=422, detail="Reranking requires hybrid mode and configuration"
        )
    try:
        if payload.mode == "lexical":
            rows = lexical_search(session, workspace_id, query, payload.limit, payload.document_id)
        else:
            reranker = TEIReranker(settings.reranker_base_url) if payload.rerank else None
            rows = hybrid_search(
                session,
                workspace_id,
                query,
                payload.limit,
                provider,
                reranker,
                payload.document_id,
            )
        return [HybridHit(**row) for row in rows]
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Retrieval unavailable") from exc


class CitationResponse(BaseModel):
    source_id: str
    chunk_id: UUID
    document_id: UUID
    filename: str
    page_number: int


class AskResponse(BaseModel):
    answer: str
    abstained: bool
    citations: list[CitationResponse]


@router.post("/workspaces/{workspace_id}/ask", response_model=AskResponse)
def ask_workspace(
    workspace_id: UUID,
    payload: HybridSearchRequest,
    session: SessionDep,
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> AskResponse:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    validate_document_filter(session, workspace_id, payload.document_id)

    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be blank")

    if payload.rerank and (payload.mode != "hybrid" or not settings.reranker_base_url):
        raise HTTPException(
            status_code=422, detail="Reranking requires hybrid mode and configuration"
        )

    try:
        if payload.mode == "lexical":
            hits = lexical_search(session, workspace_id, query, payload.limit, payload.document_id)
        else:
            reranker = TEIReranker(settings.reranker_base_url) if payload.rerank else None
            hits = hybrid_search(
                session,
                workspace_id,
                query,
                payload.limit,
                provider,
                reranker,
                payload.document_id,
            )
        sources = build_sources(hits)
    except Exception as exc:
        logger.exception("Retrieval failed for workspace %s", workspace_id)
        raise HTTPException(status_code=503, detail="Retrieval unavailable") from exc

    try:
        result = generate_answer(query, sources, llm)
    except Exception as exc:
        logger.exception("Answer generation failed for workspace %s", workspace_id)
        raise HTTPException(status_code=503, detail="Answer generation unavailable") from exc

    return AskResponse(
        answer=result.answer,
        abstained=result.abstained,
        citations=[
            CitationResponse(
                source_id=source.source_id,
                chunk_id=source.chunk_id,
                document_id=source.document_id,
                filename=source.filename,
                page_number=source.page_number,
            )
            for source in result.citations
        ],
    )


class ConversationResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    title: str | None
    created_at: datetime


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sequence_number: int
    role: str
    content: str
    abstained: bool | None
    citations: list[CitationResponse] | None
    created_at: datetime


class ConversationAskResponse(AskResponse):
    conversation_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID


def require_conversation(
    session: Session,
    workspace_id: UUID,
    conversation_id: UUID,
    *,
    lock: bool = False,
) -> Conversation:
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.workspace_id == workspace_id,
    )
    if lock:
        statement = statement.with_for_update()

    conversation = session.scalar(statement)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.post(
    "/workspaces/{workspace_id}/conversations",
    status_code=201,
    response_model=ConversationResponse,
)
def create_conversation(
    workspace_id: UUID,
    session: SessionDep,
) -> Conversation:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    conversation = Conversation(workspace_id=workspace_id)
    session.add(conversation)
    session.commit()
    return conversation


@router.patch(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
def update_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: ConversationUpdate,
    session: SessionDep,
) -> Conversation:
    conversation = require_conversation(session, workspace_id, conversation_id, lock=True)
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Conversation title cannot be blank")
    conversation.title = title
    session.commit()
    return conversation


@router.delete(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    status_code=204,
    response_class=Response,
)
def delete_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    session: SessionDep,
) -> Response:
    conversation = require_conversation(session, workspace_id, conversation_id, lock=True)
    session.delete(conversation)
    session.commit()
    return Response(status_code=204)


@router.get(
    "/workspaces/{workspace_id}/conversations",
    response_model=list[ConversationResponse],
)
def list_conversations(
    workspace_id: UUID,
    session: SessionDep,
) -> list[Conversation]:
    if session.get(Workspace, workspace_id) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    return list(
        session.scalars(
            select(Conversation)
            .where(Conversation.workspace_id == workspace_id)
            .order_by(Conversation.created_at, Conversation.id)
        )
    )


@router.get(
    "/workspaces/{workspace_id}/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
def list_messages(
    workspace_id: UUID,
    conversation_id: UUID,
    session: SessionDep,
) -> list[ConversationMessage]:
    require_conversation(session, workspace_id, conversation_id)

    return list(
        session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.sequence_number)
        )
    )


@router.post(
    "/workspaces/{workspace_id}/conversations/{conversation_id}/ask",
    response_model=ConversationAskResponse,
)
def ask_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: HybridSearchRequest,
    session: SessionDep,
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> ConversationAskResponse:
    conversation = require_conversation(session, workspace_id, conversation_id)

    result = ask_workspace(workspace_id, payload, session, provider, llm)

    # Lock only after generation, so concurrent LLM requests do not
    # hold the conversation row lock while waiting for the model.
    require_conversation(session, workspace_id, conversation_id, lock=True)

    last_sequence = (
        session.scalar(
            select(func.max(ConversationMessage.sequence_number)).where(
                ConversationMessage.conversation_id == conversation_id
            )
        )
        or 0
    )

    user_message = ConversationMessage(
        conversation_id=conversation_id,
        sequence_number=last_sequence + 1,
        role="user",
        content=payload.query.strip(),
    )
    assistant_message = ConversationMessage(
        conversation_id=conversation_id,
        sequence_number=last_sequence + 2,
        role="assistant",
        content=result.answer,
        abstained=result.abstained,
        citations=[citation.model_dump(mode="json") for citation in result.citations],
    )

    if conversation.title is None:
        conversation.title = payload.query.strip()[:120]

    session.add_all([user_message, assistant_message])
    session.flush()

    response = ConversationAskResponse(
        **result.model_dump(),
        conversation_id=conversation_id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
    )

    session.commit()
    return response
