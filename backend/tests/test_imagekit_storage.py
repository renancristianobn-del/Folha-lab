"""Unit and endpoint tests for ImageKitStorage, Settings validation, factory, and isolation."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from imagekitio import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    ImageKit,
    NotFoundError,
)
from pydantic import ValidationError

from app.api.dependencies import get_current_user
from app.api.v1.endpoints.analyses import get_storage
from app.core.config import Settings
from app.core.database import get_db_session
from app.main import app
from app.repositories import botanical_repository
from app.repositories.botanical_repository import PlantImageRecord
from app.repositories.user_repository import UserRecord
from app.services.image_processing.storage import (
    LocalFileStorage,
    StorageError,
    StorageNotFoundError,
    get_storage_backend,
)
from app.services.image_processing.validator import build_storage_path
from app.services.imagekit_storage import (
    ImageKitStorage,
    encode_imagekit_reference,
    parse_imagekit_reference,
    sanitize_storage_key,
)

FAKE_PRIVATE_KEY = "private_test_super_secret_do_not_leak_987654321"
FAKE_PUBLIC_KEY = "public_test_key_123456789"
FAKE_ENDPOINT = "https://ik.imagekit.io/folhalab_test"


def _imagekit_settings(**overrides: Any) -> Settings:
    params: dict[str, Any] = {
        "_env_file": None,
        "storage_backend": "imagekit",
        "imagekit_private_key": FAKE_PRIVATE_KEY,
        "imagekit_public_key": FAKE_PUBLIC_KEY,
        "imagekit_url_endpoint": FAKE_ENDPOINT,
        "imagekit_timeout_seconds": 10.0,
        "imagekit_signed_url_expire_seconds": 180,
    }
    params.update(overrides)
    return Settings(**params)


def _dummy_request(url: str = "https://upload.imagekit.io/api/v1/files/upload") -> httpx.Request:
    return httpx.Request("POST", url)


class _FakeImageKitFiles:
    def __init__(self, store: dict[str, tuple[str, bytes]]) -> None:
        self.store = store
        self.upload_calls: list[dict[str, Any]] = []
        self.delete_calls: list[str] = []

    def upload(self, **kwargs: Any) -> SimpleNamespace:
        self.upload_calls.append(kwargs)
        file_arg = kwargs["file"]
        content = file_arg[1] if isinstance(file_arg, tuple) else file_arg
        folder = str(kwargs["folder"]).rstrip("/")
        file_name = str(kwargs["file_name"])
        file_path = f"{folder}/{file_name}"
        file_id = f"ikf_{uuid.uuid4().hex[:16]}"
        self.store[file_id] = (file_path, content)
        return SimpleNamespace(
            file_id=file_id,
            file_path=file_path,
            is_private_file=kwargs.get("is_private_file", False),
            size=len(content),
        )

    def delete(self, file_id: str, **kwargs: Any) -> None:
        self.delete_calls.append(file_id)
        if file_id not in self.store:
            resp = httpx.Response(404, request=_dummy_request())
            raise NotFoundError("File not found", response=resp, body=None)
        del self.store[file_id]

    def get(self, file_id: str, **kwargs: Any) -> SimpleNamespace:
        if file_id not in self.store:
            resp = httpx.Response(404, request=_dummy_request())
            raise NotFoundError("File not found", response=resp, body=None)
        file_path, content = self.store[file_id]
        return SimpleNamespace(file_id=file_id, file_path=file_path, size=len(content))


class _FakeImageKitClient:
    """In-memory ImageKit v5 fake reusing the real SDK URL signing helper."""

    def __init__(self, private_key: str = FAKE_PRIVATE_KEY) -> None:
        self.store: dict[str, tuple[str, bytes]] = {}
        self.files = _FakeImageKitFiles(self.store)
        self.assets = SimpleNamespace(list=lambda **kwargs: [])
        self.helper = ImageKit(private_key=private_key).helper

    def build_mock_http_client(self) -> httpx.Client:
        def _handler(request: httpx.Request) -> httpx.Response:
            # Private files require signed query parameters ik-t and ik-s
            if "ik-s" not in request.url.params or "ik-t" not in request.url.params:
                return httpx.Response(401, content=b"Unauthorized")

            requested_path = request.url.path
            # Strip endpoint prefix (/folhalab_test)
            prefix = "/folhalab_test"
            if requested_path.startswith(prefix):
                requested_path = requested_path[len(prefix) :]

            for _, (stored_path, payload) in self.store.items():
                if stored_path == requested_path:
                    if request.method == "HEAD":
                        return httpx.Response(200)
                    return httpx.Response(200, content=payload)
            return httpx.Response(404, content=b"Not Found")

        return httpx.Client(transport=httpx.MockTransport(_handler))


# ---------------------------------------------------------------------------
# 1, 2, 3. Upload, signed retrieval, delete, exists & path-traversal defense
# ---------------------------------------------------------------------------
def test_imagekit_upload_signed_read_exists_and_delete() -> None:
    fake_client = _FakeImageKitClient()
    http_client = fake_client.build_mock_http_client()
    storage = ImageKitStorage(
        _imagekit_settings(),
        client=fake_client,
        http_client=http_client,
    )

    user_id = uuid.uuid4()
    analysis_id = uuid.uuid4()
    image_id = uuid.uuid4()
    key = build_storage_path(user_id=user_id, analysis_id=analysis_id, image_id=image_id)
    payload = b"\xff\xd8\xff\xe0normalized-jpeg-bytes"

    # 1. Upload bem-sucedido como arquivo privado
    stored = storage.save(payload, storage_path=key, mime_type="image/jpeg")
    assert stored.file_size == len(payload)
    assert stored.mime_type == "image/jpeg"
    assert stored.storage_path.startswith("imagekit:ikf_")
    assert f"/folhalab/analyses/{user_id}/{analysis_id}/{image_id}.jpg" in stored.storage_path

    assert len(fake_client.files.upload_calls) == 1
    upload_kwargs = fake_client.files.upload_calls[0]
    assert upload_kwargs["is_private_file"] is True
    assert upload_kwargs["use_unique_file_name"] is False
    assert upload_kwargs["folder"] == f"/folhalab/analyses/{user_id}/{analysis_id}"
    assert upload_kwargs["file_name"] == f"{image_id}.jpg"

    # Signed URL carries short-lived expiry (ik-t) and HMAC signature (ik-s), never private key
    signed_url = storage.generate_signed_url(stored.storage_path, expires_in=120)
    assert signed_url.startswith(FAKE_ENDPOINT)
    assert "ik-t=" in signed_url
    assert "ik-s=" in signed_url
    assert FAKE_PRIVATE_KEY not in signed_url

    # 2. Recuperacao de imagem via URL assinada
    assert storage.exists(stored.storage_path) is True
    assert storage.read(stored.storage_path) == payload

    # 3. Exclusao e idempotencia
    storage.delete(stored.storage_path)
    assert storage.exists(stored.storage_path) is False
    # Second delete must not raise
    storage.delete(stored.storage_path)

    with pytest.raises(StorageNotFoundError):
        storage.read(stored.storage_path)

    # Path traversal defense
    with pytest.raises(StorageError, match="traversal|invalido"):
        sanitize_storage_key("../../etc/passwd")
    with pytest.raises(StorageError, match="Referencia|Identificador"):
        parse_imagekit_reference("imagekit:bad/id:/folhalab/x.jpg")
    with pytest.raises(StorageError):
        encode_imagekit_reference("ik_1", "/folhalab/../escape.jpg")


# ---------------------------------------------------------------------------
# 4. Erro de autenticacao (sem fallback local silencioso)
# ---------------------------------------------------------------------------
def test_imagekit_authentication_error_raises_storage_error_without_local_fallback(
    tmp_path: Path,
) -> None:
    class _AuthFailFiles:
        def upload(self, **kwargs: Any) -> Any:
            resp = httpx.Response(401, request=_dummy_request())
            raise AuthenticationError(
                f"Invalid private key {FAKE_PRIVATE_KEY}",
                response=resp,
                body=None,
            )

    fake_client = SimpleNamespace(
        files=_AuthFailFiles(),
        helper=ImageKit(private_key=FAKE_PRIVATE_KEY).helper,
        assets=SimpleNamespace(list=lambda **kwargs: []),
    )
    settings = _imagekit_settings(storage_local_path=str(tmp_path))
    storage = ImageKitStorage(settings, client=fake_client)

    with pytest.raises(StorageError, match="autenticacao") as exc_info:
        storage.save(b"bytes", storage_path="analyses/u/a/img.jpg", mime_type="image/jpeg")

    assert FAKE_PRIVATE_KEY not in str(exc_info.value)
    # Zero fallback local files written
    assert list(tmp_path.rglob("*")) == []


# ---------------------------------------------------------------------------
# 5. Erro de rede e timeout (upload e download)
# ---------------------------------------------------------------------------
def test_imagekit_network_and_timeout_errors_raise_storage_error(tmp_path: Path) -> None:
    class _NetworkFailFiles:
        def upload(self, **kwargs: Any) -> Any:
            raise APIConnectionError(request=_dummy_request())

        def delete(self, file_id: str, **kwargs: Any) -> None:
            raise APITimeoutError(request=_dummy_request())

    def _timeout_http(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("connect timed out", request=request)

    fake_client = SimpleNamespace(
        files=_NetworkFailFiles(),
        helper=ImageKit(private_key=FAKE_PRIVATE_KEY).helper,
        assets=SimpleNamespace(list=lambda **kwargs: []),
    )
    settings = _imagekit_settings(storage_local_path=str(tmp_path))
    storage = ImageKitStorage(
        settings,
        client=fake_client,
        http_client=httpx.Client(transport=httpx.MockTransport(_timeout_http)),
    )

    with pytest.raises(StorageError, match="rede|timeout"):
        storage.save(b"bytes", storage_path="analyses/u/a/img.jpg", mime_type="image/jpeg")

    with pytest.raises(StorageError, match="Timeout"):
        storage.read("imagekit:ikf_123:/folhalab/analyses/u/a/img.jpg")

    with pytest.raises(StorageError, match="rede|timeout"):
        storage.delete("imagekit:ikf_123:/folhalab/analyses/u/a/img.jpg")

    assert list(tmp_path.rglob("*")) == []


# ---------------------------------------------------------------------------
# 6. Arquivo inexistente
# ---------------------------------------------------------------------------
def test_imagekit_not_found_raises_storage_not_found_error() -> None:
    fake_client = _FakeImageKitClient()
    storage = ImageKitStorage(
        _imagekit_settings(),
        client=fake_client,
        http_client=fake_client.build_mock_http_client(),
    )
    missing_ref = "imagekit:ikf_nonexistent:/folhalab/analyses/u/a/missing.jpg"
    assert storage.exists(missing_ref) is False
    with pytest.raises(StorageNotFoundError, match="nao encontrado"):
        storage.read(missing_ref)


# ---------------------------------------------------------------------------
# 7 & 8. Validacao de configuracao e selecao correta da factory
# ---------------------------------------------------------------------------
def test_settings_validation_and_storage_factory_selection(tmp_path: Path) -> None:
    # Local backend does NOT require ImageKit credentials
    local_settings = Settings(
        _env_file=None,
        storage_backend="local",
        storage_local_path=str(tmp_path),
        imagekit_private_key=None,
        imagekit_public_key=None,
        imagekit_url_endpoint=None,
    )
    local_backend = get_storage_backend(local_settings)
    assert isinstance(local_backend, LocalFileStorage)

    # ImageKit backend with valid credentials selects ImageKitStorage
    ik_settings = _imagekit_settings()
    ik_backend = get_storage_backend(ik_settings)
    assert isinstance(ik_backend, ImageKitStorage)

    # Missing credentials fail fast with clear variable names and no secret leak
    with pytest.raises(ValidationError, match="IMAGEKIT_PRIVATE_KEY"):
        Settings(
            _env_file=None,
            storage_backend="imagekit",
            imagekit_private_key=None,
            imagekit_public_key=FAKE_PUBLIC_KEY,
            imagekit_url_endpoint=FAKE_ENDPOINT,
        )

    with pytest.raises(ValidationError, match="IMAGEKIT_PUBLIC_KEY"):
        Settings(
            _env_file=None,
            storage_backend="imagekit",
            imagekit_private_key=FAKE_PRIVATE_KEY,
            imagekit_public_key="",
            imagekit_url_endpoint=FAKE_ENDPOINT,
        )

    with pytest.raises(ValidationError, match="IMAGEKIT_URL_ENDPOINT"):
        Settings(
            _env_file=None,
            storage_backend="imagekit",
            imagekit_private_key=FAKE_PRIVATE_KEY,
            imagekit_public_key=FAKE_PUBLIC_KEY,
            imagekit_url_endpoint="not-a-url",
        )

    # Unsupported storage backend is explicitly rejected by Literal["local", "imagekit"]
    with pytest.raises(ValidationError, match="local.*imagekit"):
        Settings(_env_file=None, storage_backend="r2")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 9. Garantia de que a chave privada nunca aparece em logs
# ---------------------------------------------------------------------------
def test_imagekit_private_key_never_appears_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    from app.core.logging import configure_logging

    configure_logging("INFO")
    assert logging.getLogger("httpx").level >= logging.WARNING
    caplog.set_level(logging.DEBUG, logger="app")

    fake_client = _FakeImageKitClient()
    storage = ImageKitStorage(
        _imagekit_settings(),
        client=fake_client,
        http_client=fake_client.build_mock_http_client(),
    )
    stored = storage.save(
        b"leaf-photo",
        storage_path="analyses/u/a/img.jpg",
        mime_type="image/jpeg",
    )
    _ = storage.read(stored.storage_path)
    storage.delete(stored.storage_path)

    # Also trigger an error whose raw message contains the private key
    class _LeakyErrorFiles:
        def upload(self, **kwargs: Any) -> Any:
            resp = httpx.Response(401, request=_dummy_request())
            raise AuthenticationError(
                f"Auth failed with key={FAKE_PRIVATE_KEY}",
                response=resp,
                body={"secret": FAKE_PRIVATE_KEY},
            )

    failing_storage = ImageKitStorage(
        _imagekit_settings(),
        client=SimpleNamespace(
            files=_LeakyErrorFiles(),
            helper=fake_client.helper,
            assets=fake_client.assets,
        ),
    )
    with pytest.raises(StorageError) as exc_info:
        failing_storage.save(b"x", storage_path="analyses/u/a/fail.jpg", mime_type="image/jpeg")

    all_logs = caplog.text
    assert FAKE_PRIVATE_KEY not in all_logs
    assert FAKE_PRIVATE_KEY not in str(exc_info.value)
    assert "ik-s=" not in all_logs


# ---------------------------------------------------------------------------
# 10. Isolamento entre usuarios no endpoint GET /api/v1/analyses/{id}/images/{img_id}
# ---------------------------------------------------------------------------
def test_authenticated_image_endpoint_enforces_user_isolation_with_imagekit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    analysis_id = uuid.uuid4()
    image_id = uuid.uuid4()
    now = datetime.now(UTC)

    owner_user = UserRecord(
        id=owner_id,
        name="Pesquisadora Ana",
        email="ana@example.com",
        password_hash="argon2-hash",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    other_user = UserRecord(
        id=other_user_id,
        name="Outro Usuario",
        email="outro@example.com",
        password_hash="argon2-hash",
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    fake_client = _FakeImageKitClient()
    storage = ImageKitStorage(
        _imagekit_settings(),
        client=fake_client,
        http_client=fake_client.build_mock_http_client(),
    )
    storage_key = build_storage_path(
        user_id=owner_id,
        analysis_id=analysis_id,
        image_id=image_id,
    )
    payload = b"\xff\xd8\xff\xe0private-folhalab-plant-bytes"
    stored = storage.save(payload, storage_path=storage_key, mime_type="image/jpeg")

    read_spy_calls: list[str] = []
    original_read = storage.read

    def _spied_read(path: str) -> bytes:
        read_spy_calls.append(path)
        return original_read(path)

    monkeypatch.setattr(storage, "read", _spied_read)

    def _fake_get_image_for_user(
        session: Any,
        *,
        analysis_id: uuid.UUID,
        image_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> PlantImageRecord | None:
        if user_id == owner_id and analysis_id == analysis_id and image_id == image_id:
            return PlantImageRecord(
                id=image_id,
                analysis_id=analysis_id,
                image_type="leaf",
                storage_path=stored.storage_path,
                mime_type="image/jpeg",
                file_size=len(payload),
                created_at=now,
            )
        return None

    monkeypatch.setattr(botanical_repository, "get_image_for_user", _fake_get_image_for_user)

    active_user: dict[str, UserRecord] = {"user": other_user}

    def _override_user() -> UserRecord:
        return active_user["user"]

    def _override_db() -> Any:
        yield object()

    app.dependency_overrides[get_current_user] = _override_user
    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_storage] = lambda: storage

    try:
        client = TestClient(app)

        # Cross-user access MUST be blocked (404) and MUST NOT hit ImageKitStorage.read
        resp_other = client.get(f"/api/v1/analyses/{analysis_id}/images/{image_id}")
        assert resp_other.status_code == 404
        assert read_spy_calls == []

        # Owner receives binary bytes with private caching header
        active_user["user"] = owner_user
        resp_owner = client.get(f"/api/v1/analyses/{analysis_id}/images/{image_id}")
        assert resp_owner.status_code == 200
        assert resp_owner.content == payload
        assert resp_owner.headers["content-type"] == "image/jpeg"
        assert resp_owner.headers["cache-control"] == "private, max-age=300"
        assert read_spy_calls == [stored.storage_path]
    finally:
        app.dependency_overrides.clear()
