"""Unit tests for secure Pillow image validation, EXIF stripping, and storage backend."""

import uuid
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.services.image_processing.storage import (
    LocalFileStorage,
    StorageError,
    StorageNotFoundError,
)
from app.services.image_processing.validator import (
    ImageValidationError,
    build_storage_path,
    detect_mime_from_magic_bytes,
    validate_and_normalize_image,
)


def _make_image_bytes(
    *,
    fmt: str = "JPEG",
    size: tuple[int, int] = (240, 180),
    color: tuple[int, ...] = (46, 139, 87),
    mode: str = "RGB",
    with_exif: bool = False,
) -> bytes:
    buf = BytesIO()
    img = Image.new(mode, size, color=color)
    save_kwargs: dict = {}
    if with_exif and fmt == "JPEG":
        exif = img.getexif()
        exif[0x010F] = "CameraPrivada"  # Make tag
        exif[0x0110] = "ModeloGPS"  # Model tag
        save_kwargs["exif"] = exif.tobytes()
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def test_validate_and_normalize_strips_exif_metadata() -> None:
    raw = _make_image_bytes(fmt="JPEG", size=(320, 240), with_exif=True)
    with Image.open(BytesIO(raw)) as original:
        assert len(original.getexif()) >= 2

    processed = validate_and_normalize_image(raw, max_size_bytes=5 * 1024 * 1024)
    assert processed.mime_type == "image/jpeg"
    assert processed.original_mime_type == "image/jpeg"
    assert processed.width == 320
    assert processed.height == 240

    with Image.open(BytesIO(processed.content)) as sanitized:
        assert len(sanitized.getexif()) == 0


def test_validate_supports_png_rgba_and_webp_and_resizes_large_images() -> None:
    png_rgba = _make_image_bytes(
        fmt="PNG",
        size=(600, 400),
        color=(50, 140, 80, 200),
        mode="RGBA",
    )
    processed_png = validate_and_normalize_image(
        png_rgba,
        max_size_bytes=5 * 1024 * 1024,
        max_dimension_px=300,
    )
    assert processed_png.original_mime_type == "image/png"
    assert processed_png.mime_type == "image/jpeg"
    assert processed_png.width <= 300 and processed_png.height <= 300

    webp_bytes = _make_image_bytes(fmt="WEBP", size=(160, 160))
    processed_webp = validate_and_normalize_image(webp_bytes, max_size_bytes=5 * 1024 * 1024)
    assert processed_webp.original_mime_type == "image/webp"


def test_validate_rejects_invalid_magic_bytes_corrupted_small_and_oversized() -> None:
    assert detect_mime_from_magic_bytes(b"not an image at all") is None

    with pytest.raises(ImageValidationError, match="vazio"):
        validate_and_normalize_image(b"", max_size_bytes=1024 * 1024)

    with pytest.raises(ImageValidationError, match="Formato"):
        validate_and_normalize_image(b"MZ fake executable bytes", max_size_bytes=1024 * 1024)

    # Valid JPEG magic bytes followed by corrupted payload
    with pytest.raises(ImageValidationError, match="corrompido|valido"):
        validate_and_normalize_image(
            b"\xff\xd8\xff\xe0" + b"broken" * 20,
            max_size_bytes=1024 * 1024,
        )

    # Too small resolution (< 64x64)
    tiny = _make_image_bytes(size=(32, 32))
    with pytest.raises(ImageValidationError, match="Resolucao insuficiente"):
        validate_and_normalize_image(tiny, max_size_bytes=1024 * 1024)

    # Exceeds byte cap
    normal = _make_image_bytes(size=(200, 200))
    with pytest.raises(ImageValidationError, match="excede o limite"):
        validate_and_normalize_image(normal, max_size_bytes=100)


def test_local_file_storage_crud_and_path_traversal_defense(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    key = build_storage_path(
        user_id=uuid.uuid4(),
        analysis_id=uuid.uuid4(),
        image_id=uuid.uuid4(),
    )
    saved = storage.save(b"sample-bytes", storage_path=key, mime_type="image/jpeg")
    assert saved.file_size == len(b"sample-bytes")
    assert storage.exists(key) is True
    assert storage.read(key) == b"sample-bytes"

    storage.delete(key)
    assert storage.exists(key) is False

    with pytest.raises(StorageNotFoundError):
        storage.read(key)

    with pytest.raises(StorageError):
        storage.save(b"evil", storage_path="../../escape.jpg", mime_type="image/jpeg")
