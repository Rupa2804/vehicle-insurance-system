"""In-memory stand-ins for external services used in tests."""

from app.services.storage_service import StorageError, StoredObject

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 56
PDF = b"%PDF-1.7\n" + b"\x00" * 55


class FakeStorage:
    """Behaves like Supabase Storage: the test "uploads" by calling put()."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.deleted: list[str] = []
        self.fail = False

    def put(self, path: str, body: bytes, content_type: str) -> None:
        self.objects[path] = (body, content_type)

    def create_upload_url(self, path: str) -> str:
        if self.fail:
            raise StorageError("down")
        return f"https://storage.test/upload/{path}?token=t"

    def create_download_url(self, path, expires_in, download_name=None) -> str:
        url = f"https://storage.test/sign/{path}?token=t&expires={expires_in}"
        if download_name:
            url += f"&download={download_name}"
        return url

    def object_info(self, path: str):
        if path not in self.objects:
            return None
        body, content_type = self.objects[path]
        return StoredObject(size_bytes=len(body), content_type=content_type)

    def read_head(self, path: str, length: int = 32) -> bytes:
        return self.objects[path][0][:length]

    def delete(self, paths: list[str]) -> None:
        for path in paths:
            self.objects.pop(path, None)
            self.deleted.append(path)
