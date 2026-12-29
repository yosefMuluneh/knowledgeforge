import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from app.storage import PostgresDocumentStorage, document_files


def make_storage() -> tuple[object, PostgresDocumentStorage]:
    engine = create_engine("sqlite://")
    document_files.create(engine)
    return engine, PostgresDocumentStorage(engine)


def test_postgres_storage_save_read_delete() -> None:
    engine, storage = make_storage()
    try:
        content = b"%PDF-1.7\nexample"
        storage.save("workspace/document.pdf", content)
        assert storage.read("workspace/document.pdf") == content

        storage.delete("workspace/document.pdf")

        with pytest.raises(FileNotFoundError):
            storage.read("workspace/document.pdf")
    finally:
        engine.dispose()


def test_postgres_storage_rejects_duplicate_keys() -> None:
    engine, storage = make_storage()
    try:
        storage.save("document.pdf", b"original")

        with pytest.raises(IntegrityError):
            storage.save("document.pdf", b"replacement")

        assert storage.read("document.pdf") == b"original"
    finally:
        engine.dispose()


@pytest.mark.parametrize("key", ["", "../outside.pdf", "/outside.pdf", "."])
def test_postgres_storage_rejects_path_traversal(key: str) -> None:
    engine, storage = make_storage()
    try:
        with pytest.raises(ValueError):
            storage.save(key, b"data")
    finally:
        engine.dispose()
