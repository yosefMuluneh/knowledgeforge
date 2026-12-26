from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models import Document, Workspace
from app.storage import DocumentStorage


class WorkspaceNotFoundError(Exception):
    pass


def store_document(
    session: Session,
    storage: DocumentStorage,
    workspace_id: UUID,
    filename: str,
    content: bytes,
) -> Document:
    if session.get(Workspace, workspace_id) is None:
        raise WorkspaceNotFoundError

    key = f"{workspace_id}/{uuid4()}.pdf"
    storage.save(key, content)
    try:
        document = Document(workspace_id=workspace_id, filename=filename, storage_key=key)
        session.add(document)
        session.flush()
        session.refresh(document)
        session.commit()
    except Exception:
        session.rollback()
        storage.delete(key)
        raise
    return document
