from sqlalchemy import create_engine

from app.storage import PostgresDocumentStorage, document_files


def make_storage():
    engine = create_engine("sqlite://")
    document_files.create(engine)
    return engine, PostgresDocumentStorage(engine)


def test_postgres_storage_save_read_delete():
    engine, storage = make_storage()
    try:
        content = b"%PDF-1.7\nexample"
        storage.save("workspace/document.pdf", content)
        assert storage.read("workspace/document.pdf") == content
        storage.delete("workspace/document.pdf")
        try:
            storage.read("workspace/document.pdf")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("Deleted PDF should not be readable")
    finally:
        engine.dispose()


def test_postgres_storage_rejects_duplicate_keys():
    engine, storage = make_storage()
    try:
        storage.save("document.pdf", b"original")
        try:
            storage.save("document.pdf", b"replacement")
        except Exception:
            pass
        else:
            raise AssertionError("Existing PDF must not be overwritten")
        assert storage.read("document.pdf") == b"original"
    finally:
        engine.dispose()


def test_postgres_storage_rejects_path_traversal():
    engine, storage = make_storage()
    try:
        for key in ("", "../outside.pdf", "/outside.pdf", "."):
            try:
                storage.save(key, b"data")
            except ValueError:
                continue
            raise AssertionError(f"Invalid storage key was accepted: {key!r}")
    finally:
        engine.dispose()
