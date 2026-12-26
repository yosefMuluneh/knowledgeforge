from pathlib import Path

import pytest

from app.storage import LocalDocumentStorage


def test_save_read_delete(tmp_path: Path) -> None:
    storage = LocalDocumentStorage(tmp_path)
    storage.save("workspace/document.pdf", b"%PDF-example")
    assert storage.read("workspace/document.pdf") == b"%PDF-example"
    storage.delete("workspace/document.pdf")
    assert not (tmp_path / "workspace/document.pdf").exists()
    storage.delete("workspace/document.pdf")


def test_existing_file_not_overwritten(tmp_path: Path) -> None:
    storage = LocalDocumentStorage(tmp_path)
    storage.save("document.pdf", b"original")
    with pytest.raises(FileExistsError):
        storage.save("document.pdf", b"replacement")
    assert storage.read("document.pdf") == b"original"


@pytest.mark.parametrize("key", ["", "../outside.pdf", "/outside.pdf", "."])
def test_invalid_keys_rejected(tmp_path: Path, key: str) -> None:
    storage = LocalDocumentStorage(tmp_path)
    with pytest.raises(ValueError):
        storage.save(key, b"data")


def test_symlink_outside_root_rejected(tmp_path: Path) -> None:
    root = tmp_path / "storage"
    root.mkdir()
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    storage = LocalDocumentStorage(root)
    with pytest.raises(ValueError):
        storage.save("link/outside.pdf", b"data")
