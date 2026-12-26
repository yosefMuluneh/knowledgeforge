"""Run with: uv run python -m app.worker"""

import argparse
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine
from app.ingestion import DocumentStateError, process_document
from app.models import Document
from app.storage import LocalDocumentStorage

logger = logging.getLogger(__name__)


def process_next_document() -> bool:
    with Session(engine) as session:
        document_id = session.scalar(
            select(Document.id)
            .where(Document.status == "pending")
            .order_by(Document.created_at, Document.id)
            .limit(1)
        )
        if document_id is None:
            return False
        try:
            process_document(session, LocalDocumentStorage(settings.storage_root), document_id)
        except DocumentStateError:
            # Another worker may have claimed the same document.
            logger.info("Document already claimed: %s", document_id)
        except Exception:
            logger.exception("Document processing failed: %s", document_id)
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Process pending documents")
    parser.add_argument("--once", action="store_true", help="Process at most one document")
    parser.add_argument("--poll-interval", type=float, default=2.0)
    args = parser.parse_args()
    if args.poll_interval <= 0:
        parser.error("--poll-interval must be positive")
    logging.basicConfig(level=logging.INFO)
    try:
        while True:
            processed = process_next_document()
            if args.once:
                return
            if not processed:
                time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
