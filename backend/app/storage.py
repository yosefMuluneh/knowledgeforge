"""Storage abstraction for original document files."""

from pathlib import Path
from typing import Protocol

from sqlalchemy import Column, LargeBinary, MetaData, String, Table, delete, insert, select
from sqlalchemy.engine import Engine


class DocumentStorage(Protocol):
    def save(self, key: str, content: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalDocumentStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        relative = Path(key)
        if not key or relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Storage key must be a relative path without traversal")
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError("Storage key must identify a file inside the storage root")
        return path

    def save(self, key: str, content: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(content)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


document_files = Table(
    "document_files",
    MetaData(),
    Column("storage_key", String(500), primary_key=True),
    Column("content", LargeBinary, nullable=False),
)


class PostgresDocumentStorage:
    """Persist original PDF bytes in PostgreSQL for hosts with ephemeral filesystems."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _validate_key(key: str) -> str:
        relative = Path(key)
        if not key or relative.is_absolute() or ".." in relative.parts or key == ".":
            raise ValueError("Storage key must be a relative path without traversal")
        return key

    def save(self, key: str, content: bytes) -> None:
        statement = insert(document_files).values(
            storage_key=self._validate_key(key),
            content=content,
        )
        with self.engine.begin() as connection:
            connection.execute(statement)

    def read(self, key: str) -> bytes:
        with self.engine.connect() as connection:
            content = connection.execute(
                select(document_files.c.content).where(
                    document_files.c.storage_key == self._validate_key(key)
                )
            ).scalar_one_or_none()
        if content is None:
            raise FileNotFoundError(key)
        return bytes(content)

    def delete(self, key: str) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                delete(document_files).where(
                    document_files.c.storage_key == self._validate_key(key)
                )
            )


class S3DocumentStorage:
    """S3-compatible object storage, including Cloudflare R2."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "auto",
    ) -> None:
        if not all((endpoint_url, bucket, access_key_id, secret_access_key)):
            raise ValueError("S3 storage requires endpoint, bucket, access key, and secret key")
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("Install boto3 to use S3-compatible document storage") from exc

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )

    @staticmethod
    def _validate_key(key: str) -> str:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise ValueError("Storage key must be a relative object key without traversal")
        return key

    def save(self, key: str, content: bytes) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=self._validate_key(key),
            Body=content,
            ContentType="application/pdf",
        )

    def read(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=self._validate_key(key))
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._validate_key(key))


def get_document_storage() -> DocumentStorage:
    from app.config import settings

    if settings.storage_backend == "local":
        return LocalDocumentStorage(settings.storage_root)
    if settings.storage_backend == "postgres":
        from app.database import engine

        return PostgresDocumentStorage(engine)
    if settings.storage_backend == "s3":
        return S3DocumentStorage(
            endpoint_url=settings.s3_endpoint_url,
            bucket=settings.s3_bucket,
            access_key_id=settings.s3_access_key_id.get_secret_value(),
            secret_access_key=settings.s3_secret_access_key.get_secret_value(),
            region=settings.s3_region,
        )
    raise ValueError(f"Unsupported storage backend: {settings.storage_backend}")
