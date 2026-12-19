"""Official ImageKit private media storage backend implementing `StorageBackend`.

Uses the official `imagekitio` Python SDK (v5) to upload Pillow-normalized images
as private files (`is_private_file=True`) under an isolated `/folhalab/...` path
without exposing PII, private keys, or permanent public URLs.

Images are persisted in `plant_images.storage_path` using the internal reference
format `imagekit:<file_id>:<file_path>` so that:
- `read()` generates a short-lived signed URL (`ik-t` + `ik-s`) and streams bytes
  only through the authenticated endpoint `GET /api/v1/analyses/{id}/images/{img_id}`
  after verifying ownership by `user_id`.
- `delete()` and `exists()` operate directly on ImageKit's `file_id` without needing
  database schema migrations.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlsplit

import httpx
from imagekitio import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    ImageKit,
    ImageKitError,
    NotFoundError,
    PermissionDeniedError,
)

from app.core.config import Settings
from app.services.image_processing.storage import (
    StorageError,
    StorageNotFoundError,
    StoredObject,
)

logger = logging.getLogger(__name__)

IMAGEKIT_REF_PREFIX = "imagekit:"
IMAGEKIT_ROOT_FOLDER = "/folhalab"
_SAFE_FILE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def sanitize_storage_key(storage_path: str) -> str:
    """Normalize and validate a relative storage key against path traversal."""
    cleaned = storage_path.strip().replace("\\", "/").lstrip("/")
    if not cleaned or _CONTROL_CHARS_RE.search(cleaned) or ":" in cleaned:
        raise StorageError("Caminho de armazenamento invalido para o ImageKit.")

    segments = [segment for segment in cleaned.split("/") if segment]
    if not segments or any(segment in (".", "..") for segment in segments):
        raise StorageError("Tentativa de path traversal rejeitada no ImageKit.")

    return "/".join(segments)


def _normalize_remote_file_path(file_path: str) -> str:
    cleaned = file_path.strip().replace("\\", "/")
    if not cleaned or _CONTROL_CHARS_RE.search(cleaned):
        raise StorageError("Caminho remoto invalido retornado pelo ImageKit.")

    segments = [segment for segment in cleaned.split("/") if segment]
    if not segments or any(segment in (".", "..") for segment in segments):
        raise StorageError("Caminho remoto inseguro rejeitado no ImageKit.")

    return "/" + "/".join(segments)


def encode_imagekit_reference(file_id: str, file_path: str) -> str:
    """Encode ImageKit remote file identifier and normalized path into a single storage_path."""
    cleaned_id = file_id.strip()
    if not _SAFE_FILE_ID_RE.match(cleaned_id):
        raise StorageError("Identificador remoto invalido retornado pelo ImageKit.")
    normalized_path = _normalize_remote_file_path(file_path)
    return f"{IMAGEKIT_REF_PREFIX}{cleaned_id}:{normalized_path}"


def parse_imagekit_reference(storage_path: str) -> tuple[str | None, str]:
    """Decode `imagekit:<file_id>:<file_path>` or sanitize a relative storage key."""
    raw = storage_path.strip()
    if raw.startswith(IMAGEKIT_REF_PREFIX):
        remainder = raw[len(IMAGEKIT_REF_PREFIX) :]
        if ":" not in remainder:
            raise StorageError("Referencia de armazenamento ImageKit malformada.")
        file_id, remote_path = remainder.split(":", 1)
        cleaned_id = file_id.strip()
        if not _SAFE_FILE_ID_RE.match(cleaned_id):
            raise StorageError("Identificador de arquivo ImageKit invalido.")
        return cleaned_id, _normalize_remote_file_path(remote_path)

    cleaned_key = sanitize_storage_key(raw)
    if cleaned_key.startswith("folhalab/"):
        return None, f"/{cleaned_key}"
    return None, f"{IMAGEKIT_ROOT_FOLDER}/{cleaned_key}"


class ImageKitStorage:
    """Official ImageKit private storage backend adhering to `StorageBackend`."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        private_key = (settings.imagekit_private_key or "").strip()
        public_key = (settings.imagekit_public_key or "").strip()
        url_endpoint = (settings.imagekit_url_endpoint or "").strip().rstrip("/")

        missing = []
        if not private_key:
            missing.append("IMAGEKIT_PRIVATE_KEY")
        if not public_key:
            missing.append("IMAGEKIT_PUBLIC_KEY")
        if not url_endpoint:
            missing.append("IMAGEKIT_URL_ENDPOINT")
        if missing:
            raise StorageError(
                "Configuracao incompleta do ImageKit; defina: " + ", ".join(missing)
            )

        parsed_endpoint = urlsplit(url_endpoint)
        if parsed_endpoint.scheme not in ("http", "https") or not parsed_endpoint.netloc:
            raise StorageError("IMAGEKIT_URL_ENDPOINT deve ser uma URL HTTP/HTTPS valida.")

        self._url_endpoint = url_endpoint
        self._timeout_seconds = settings.imagekit_timeout_seconds
        self._signed_url_expire_seconds = settings.imagekit_signed_url_expire_seconds
        self._http_client = http_client
        self._client: Any = client or ImageKit(
            private_key=private_key,
            timeout=self._timeout_seconds,
        )

    def _request_http(self, method: str, url: str) -> httpx.Response:
        try:
            if self._http_client is not None:
                return self._http_client.request(method, url, timeout=self._timeout_seconds)
            with httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=False,
            ) as temp_client:
                return temp_client.request(method, url)
        except httpx.TimeoutException as exc:
            logger.error("ImageKit HTTP %s timeout (%s)", method, type(exc).__name__)
            raise StorageError(
                "Timeout ao comunicar com o ImageKit para recuperar imagem."
            ) from exc
        except httpx.HTTPError as exc:
            logger.error("ImageKit HTTP %s network error (%s)", method, type(exc).__name__)
            raise StorageError(
                "Erro de rede ao comunicar com o ImageKit para recuperar imagem."
            ) from exc

    def _raise_normalized_sdk_error(self, operation: str, exc: Exception) -> None:
        if isinstance(exc, NotFoundError):
            logger.warning("ImageKit %s returned not found", operation)
            raise StorageNotFoundError(
                "Arquivo de imagem nao encontrado no ImageKit."
            ) from exc
        if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
            logger.error(
                "ImageKit %s authentication/permission failure (%s)",
                operation,
                type(exc).__name__,
            )
            raise StorageError(
                "Falha de autenticacao no ImageKit. Verifique as credenciais configuradas."
            ) from exc
        if isinstance(exc, (APITimeoutError, APIConnectionError)):
            logger.error(
                "ImageKit %s network/timeout failure (%s)",
                operation,
                type(exc).__name__,
            )
            raise StorageError(
                "Erro de rede ou timeout ao comunicar com o ImageKit."
            ) from exc
        if isinstance(exc, (APIStatusError, ImageKitError)):
            status_code = getattr(exc, "status_code", None)
            logger.error(
                "ImageKit %s failed (%s, status=%s)",
                operation,
                type(exc).__name__,
                status_code,
            )
            raise StorageError("Falha operacional no servico ImageKit.") from exc
        logger.error("Unexpected ImageKit %s error (%s)", operation, type(exc).__name__)
        raise StorageError("Erro inesperado ao comunicar com o ImageKit.") from exc

    def save(self, content: bytes, *, storage_path: str, mime_type: str) -> StoredObject:
        """Upload Pillow-normalized bytes as a private file to ImageKit."""
        sanitized_key = sanitize_storage_key(storage_path)
        if "/" in sanitized_key:
            parent_dir, file_name = sanitized_key.rsplit("/", 1)
            folder = f"{IMAGEKIT_ROOT_FOLDER}/{parent_dir}"
        else:
            file_name = sanitized_key
            folder = IMAGEKIT_ROOT_FOLDER

        try:
            response = self._client.files.upload(
                file=(file_name, content, mime_type),
                file_name=file_name,
                folder=folder,
                is_private_file=True,
                use_unique_file_name=False,
                overwrite_file=True,
                timeout=self._timeout_seconds,
            )
        except Exception as exc:
            self._raise_normalized_sdk_error("upload", exc)

        file_id = (
            response.get("file_id") or response.get("fileId")
            if isinstance(response, dict)
            else getattr(response, "file_id", None)
        )
        remote_file_path = (
            response.get("file_path") or response.get("filePath")
            if isinstance(response, dict)
            else getattr(response, "file_path", None)
        )

        if not isinstance(file_id, str) or not file_id.strip():
            raise StorageError("Resposta invalida do ImageKit: file_id ausente no upload.")
        if not isinstance(remote_file_path, str) or not remote_file_path.strip():
            remote_file_path = f"{folder}/{file_name}"

        encoded_ref = encode_imagekit_reference(file_id, remote_file_path)
        logger.info(
            "ImageKit private upload completed (file_id=%s, bytes=%d)",
            file_id.strip(),
            len(content),
        )
        return StoredObject(
            storage_path=encoded_ref,
            file_size=len(content),
            mime_type=mime_type,
        )

    def generate_signed_url(
        self,
        storage_path: str,
        *,
        expires_in: int | None = None,
    ) -> str:
        """Generate a short-lived signed ImageKit URL for controlled backend delivery."""
        _, remote_file_path = parse_imagekit_reference(storage_path)
        ttl = self._signed_url_expire_seconds if expires_in is None else expires_in
        ttl = max(30, min(ttl, 3600))
        try:
            signed_url = self._client.helper.build_url(
                url_endpoint=self._url_endpoint,
                src=remote_file_path,
                signed=True,
                expires_in=ttl,
            )
        except Exception as exc:
            self._raise_normalized_sdk_error("sign_url", exc)

        if not isinstance(signed_url, str) or not signed_url.startswith(("http://", "https://")):
            raise StorageError("Nao foi possivel gerar URL assinada do ImageKit.")
        return signed_url

    def read(self, storage_path: str) -> bytes:
        """Download private image bytes using a short-lived signed URL."""
        signed_url = self.generate_signed_url(storage_path)
        response = self._request_http("GET", signed_url)

        if response.status_code == 200:
            return response.content
        if response.status_code == 404:
            raise StorageNotFoundError("Arquivo de imagem nao encontrado no ImageKit.")
        if response.status_code in (401, 403):
            logger.error("ImageKit read authorization failure (status=%d)", response.status_code)
            raise StorageError(
                "Falha de autenticacao ao recuperar imagem do ImageKit."
            )

        logger.error("ImageKit read failed with unexpected status=%d", response.status_code)
        raise StorageError(
            f"Falha ao recuperar imagem do ImageKit (HTTP {response.status_code})."
        )

    def _resolve_file_id_by_path(self, remote_file_path: str) -> str | None:
        folder, file_name = remote_file_path.rsplit("/", 1)
        folder = folder or "/"
        try:
            assets = self._client.assets.list(
                path=folder,
                search_query=f'name="{file_name}"',
                limit=10,
                timeout=self._timeout_seconds,
            )
        except Exception as exc:
            self._raise_normalized_sdk_error("list", exc)

        items = assets if isinstance(assets, list) else list(assets or [])
        for item in items:
            item_path = (
                item.get("file_path") or item.get("filePath")
                if isinstance(item, dict)
                else getattr(item, "file_path", None)
            )
            item_id = (
                item.get("file_id") or item.get("fileId")
                if isinstance(item, dict)
                else getattr(item, "file_id", None)
            )
            if item_path == remote_file_path and isinstance(item_id, str) and item_id.strip():
                return item_id.strip()
        return None

    def delete(self, storage_path: str) -> None:
        """Delete a stored private file from ImageKit (idempotent if already absent)."""
        file_id, remote_file_path = parse_imagekit_reference(storage_path)
        if file_id is None:
            file_id = self._resolve_file_id_by_path(remote_file_path)
            if file_id is None:
                return

        try:
            self._client.files.delete(file_id, timeout=self._timeout_seconds)
        except NotFoundError:
            return
        except Exception as exc:
            self._raise_normalized_sdk_error("delete", exc)

    def exists(self, storage_path: str) -> bool:
        """Check whether the referenced file exists in ImageKit."""
        file_id, _ = parse_imagekit_reference(storage_path)
        if file_id is not None:
            try:
                self._client.files.get(file_id, timeout=self._timeout_seconds)
                return True
            except NotFoundError:
                return False
            except Exception as exc:
                self._raise_normalized_sdk_error("exists", exc)

        signed_url = self.generate_signed_url(storage_path)
        response = self._request_http("HEAD", signed_url)
        if response.status_code == 200:
            return True
        if response.status_code == 404:
            return False
        if response.status_code in (401, 403):
            raise StorageError("Falha de autenticacao ao verificar imagem no ImageKit.")
        raise StorageError(
            f"Falha ao verificar existencia da imagem no ImageKit (HTTP {response.status_code})."
        )
