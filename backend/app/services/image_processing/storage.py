"""Decoupled object/file storage abstraction for plant photography.

PostgreSQL persists only metadata and `storage_path` references in `plant_images`.
Binary image files live in this storage layer, allowing seamless switching between
local filesystem storage (development/tests) and ImageKit private storage (production).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings


class StorageError(Exception):
    """Raised when storing, reading, or deleting a media asset fails."""


class StorageNotFoundError(StorageError):
    """Raised when a requested storage key does not exist."""


@dataclass(frozen=True)
class StoredObject:
    """Reference metadata returned after saving an image to storage."""

    storage_path: str
    file_size: int
    mime_type: str


class StorageBackend(Protocol):
    """Provider-agnostic storage interface."""

    def save(self, content: bytes, *, storage_path: str, mime_type: str) -> StoredObject:
        """Persist binary bytes at `storage_path`."""

    def read(self, storage_path: str) -> bytes:
        """Read binary bytes stored at `storage_path`."""

    def delete(self, storage_path: str) -> None:
        """Delete the object at `storage_path` if present."""

    def exists(self, storage_path: str) -> bool:
        """Return True if an object exists at `storage_path`."""


class LocalFileStorage:
    """Filesystem storage backend with strict path-traversal protection."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_path: str) -> Path:
        cleaned = storage_path.strip().lstrip("/").replace("\\", "/")
        if not cleaned or ".." in cleaned.split("/"):
            raise StorageError("Caminho de armazenamento invalido.")
        candidate = (self._base_dir / cleaned).resolve()
        try:
            candidate.relative_to(self._base_dir)
        except ValueError as exc:
            raise StorageError("Tentativa de acesso fora do diretorio de storage.") from exc
        return candidate

    def save(self, content: bytes, *, storage_path: str, mime_type: str) -> StoredObject:
        target = self._resolve_safe_path(storage_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        normalized_key = storage_path.strip().lstrip("/").replace("\\", "/")
        return StoredObject(
            storage_path=normalized_key,
            file_size=len(content),
            mime_type=mime_type,
        )

    def read(self, storage_path: str) -> bytes:
        target = self._resolve_safe_path(storage_path)
        if not target.is_file():
            raise StorageNotFoundError("Arquivo de imagem nao encontrado no storage.")
        return target.read_bytes()

    def delete(self, storage_path: str) -> None:
        target = self._resolve_safe_path(storage_path)
        if target.is_file():
            target.unlink()

    def exists(self, storage_path: str) -> bool:
        target = self._resolve_safe_path(storage_path)
        return target.is_file()


def get_storage_backend(settings: Settings) -> StorageBackend:
    """Resolve the active storage backend from application settings."""
    if settings.storage_backend == "local":
        return LocalFileStorage(settings.resolved_storage_path)
    if settings.storage_backend == "imagekit":
        from app.services.imagekit_storage import ImageKitStorage

        return ImageKitStorage(settings)
    raise StorageError(f"Storage backend nao suportado: {settings.storage_backend}")
