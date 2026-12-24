"""Supabase Storage access for claim evidence.

The browser never receives the service-role key. It gets short-lived signed
URLs from the API and talks to Storage directly with those, so large files do
not pass through the API server.

``SupabaseStorage`` calls the Storage REST API with httpx. Tests replace it
through the ``get_storage`` dependency with an in-memory fake that has the
same methods.
"""

from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status

from app.config.settings import settings


@dataclass
class StoredObject:
    size_bytes: int
    content_type: str


class StorageError(Exception):
    pass


class EvidenceStorage(Protocol):
    def create_upload_url(self, path: str) -> str: ...

    def create_download_url(
        self, path: str, expires_in: int, download_name: str | None = None
    ) -> str: ...

    def object_info(self, path: str) -> StoredObject | None: ...

    def read_head(self, path: str, length: int = 32) -> bytes: ...

    def delete(self, paths: list[str]) -> None: ...


class SupabaseStorage:
    def __init__(self, base_url: str, service_key: str, bucket: str, timeout: float = 15.0):
        self.base = base_url.rstrip("/") + "/storage/v1"
        self.bucket = bucket
        self.client = httpx.Client(
            timeout=timeout,
            headers={
                "Authorization": f"Bearer {service_key}",
                "apikey": service_key,
            },
        )

    def _object_path(self, path: str) -> str:
        return f"{quote(self.bucket)}/{quote(path)}"

    def _check(self, response: httpx.Response, action: str) -> httpx.Response:
        if response.status_code >= 400:
            # Never include headers or the key in the message.
            raise StorageError(f"Storage {action} failed with status {response.status_code}")
        return response

    def create_upload_url(self, path: str) -> str:
        response = self._check(
            self.client.post(f"{self.base}/object/upload/sign/{self._object_path(path)}"),
            "upload signing",
        )
        signed = response.json()["url"]
        return f"{self.base}{signed}"

    def create_download_url(
        self, path: str, expires_in: int, download_name: str | None = None
    ) -> str:
        response = self._check(
            self.client.post(
                f"{self.base}/object/sign/{self._object_path(path)}",
                json={"expiresIn": expires_in},
            ),
            "download signing",
        )
        url = f"{self.base}{response.json()['signedURL']}"
        if download_name:
            url += f"&download={quote(download_name)}"
        return url

    def object_info(self, path: str) -> StoredObject | None:
        response = self.client.head(
            f"{self.base}/object/authenticated/{self._object_path(path)}"
        )
        if response.status_code in (400, 404):
            return None
        self._check(response, "lookup")
        return StoredObject(
            size_bytes=int(response.headers.get("content-length", "0")),
            content_type=response.headers.get("content-type", "").split(";")[0].strip(),
        )

    def read_head(self, path: str, length: int = 32) -> bytes:
        response = self._check(
            self.client.get(
                f"{self.base}/object/authenticated/{self._object_path(path)}",
                headers={"Range": f"bytes=0-{length - 1}"},
            ),
            "read",
        )
        return response.content[:length]

    def delete(self, paths: list[str]) -> None:
        if not paths:
            return
        self._check(
            self.client.request(
                "DELETE",
                f"{self.base}/object/{quote(self.bucket)}",
                json={"prefixes": paths},
            ),
            "delete",
        )


_storage: SupabaseStorage | None = None


def get_storage() -> EvidenceStorage:
    """FastAPI dependency returning the configured storage client."""
    global _storage
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evidence storage is not configured",
        )
    if _storage is None:
        _storage = SupabaseStorage(
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY,
            settings.SUPABASE_EVIDENCE_BUCKET,
        )
    return _storage
