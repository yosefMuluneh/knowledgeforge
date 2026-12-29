from app.storage import S3DocumentStorage


class FakeS3Client:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        self.objects[kwargs["Key"]] = kwargs["Body"]

    def get_object(self, **kwargs):
        from io import BytesIO

        return {"Body": BytesIO(self.objects[kwargs["Key"]])}

    def delete_object(self, **kwargs):
        self.objects.pop(kwargs["Key"], None)


def test_s3_storage_save_read_delete(monkeypatch):
    client = FakeS3Client()
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: client)
    storage = S3DocumentStorage(
        endpoint_url="https://account.r2.cloudflarestorage.com",
        bucket="knowledgeforge",
        access_key_id="access",
        secret_access_key="secret",
    )

    storage.save("workspace/document.pdf", b"%PDF-example")
    assert storage.read("workspace/document.pdf") == b"%PDF-example"
    storage.delete("workspace/document.pdf")
    assert "workspace/document.pdf" not in client.objects
