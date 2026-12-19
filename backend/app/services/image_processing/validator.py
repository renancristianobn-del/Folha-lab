"""Secure botanical image validation, EXIF stripping, and normalization using Pillow.

Security guarantees:
- Never trusts filename extensions or browser-supplied Content-Type headers.
- Verifies real file magic bytes (JPEG, PNG, WebP).
- Enforces raw byte size limits, pixel count limits (decompression bomb defense),
  and minimum/maximum dimension bounds.
- Strips all EXIF and embedded metadata (including GPS coordinates) by re-encoding
  clean pixel data into a normalized JPEG buffer suitable for Pl@ntNet and storage.
"""

import uuid
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_MIME_BY_FORMAT: dict[str, str] = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}

MIN_IMAGE_DIMENSION_PX = 64


class ImageValidationError(Exception):
    """Raised when an uploaded image fails security, format, size, or integrity checks."""


@dataclass(frozen=True)
class ProcessedImage:
    """Sanitized, normalized image ready for decoupled storage and botanical analysis."""

    image_id: uuid.UUID
    content: bytes
    mime_type: str
    file_size: int
    width: int
    height: int
    original_mime_type: str


_HEIF_BRANDS = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
)


def is_heic_or_heif_magic_bytes(raw_bytes: bytes) -> bool:
    """Detect Apple/mobile ISO BMFF HEIC/HEIF container headers via magic bytes."""
    return len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp" and raw_bytes[8:12] in _HEIF_BRANDS


def detect_mime_from_magic_bytes(raw_bytes: bytes) -> str | None:
    """Inspect leading file signature bytes without trusting headers or filenames."""
    if len(raw_bytes) < 12:
        return None
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_and_normalize_image(
    raw_bytes: bytes,
    *,
    max_size_bytes: int,
    max_dimension_px: int = 2048,
    max_pixels: int = 25_000_000,
) -> ProcessedImage:
    """Validate magic bytes + Pillow decode, strip EXIF, resize, and normalize image."""
    if not raw_bytes:
        raise ImageValidationError("O arquivo enviado esta vazio.")

    if len(raw_bytes) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise ImageValidationError(
            f"A imagem excede o limite permitido de {max_mb} MB."
        )

    detected_mime = detect_mime_from_magic_bytes(raw_bytes)
    if detected_mime is None:
        if is_heic_or_heif_magic_bytes(raw_bytes):
            raise ImageValidationError(
                "Formato HEIC/HEIF não é processado diretamente pelo servidor. "
                "Converta para JPEG, PNG ou WebP (ou ative 'Mais Compatível' na câmera do iOS)."
            )
        raise ImageValidationError(
            "Formato de imagem não suportado. Envie uma fotografia válida em JPEG, PNG ou WebP."
        )

    # Guard against decompression bombs before decoding
    previous_max_pixels = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        # First pass: structural integrity verification
        with Image.open(BytesIO(raw_bytes)) as probe:
            pillow_format = (probe.format or "").upper()
            real_mime = ALLOWED_MIME_BY_FORMAT.get(pillow_format)
            if real_mime is None or real_mime != detected_mime:
                raise ImageValidationError(
                    "O conteudo real da imagem nao corresponde a um JPEG, PNG ou WebP valido."
                )
            width, height = probe.size
            if width < MIN_IMAGE_DIMENSION_PX or height < MIN_IMAGE_DIMENSION_PX:
                min_px = MIN_IMAGE_DIMENSION_PX
                raise ImageValidationError(
                    f"Resolucao insuficiente ({width}x{height}px). "
                    f"Envie uma imagem com pelo menos {min_px}x{min_px}px."
                )
            if width * height > max_pixels:
                raise ImageValidationError(
                    "A imagem excede o limite maximo de pixels suportado para processamento seguro."
                )
            probe.verify()

        # Second pass: decode, EXIF auto-orient, resize, and clean re-encode (strips EXIF)
        with Image.open(BytesIO(raw_bytes)) as source:
            source.load()
            oriented = ImageOps.exif_transpose(source)

            if oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            ):
                rgba = oriented.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[3])
                rgb_image = background
            else:
                rgb_image = oriented.convert("RGB")

            if rgb_image.width > max_dimension_px or rgb_image.height > max_dimension_px:
                rgb_image.thumbnail((max_dimension_px, max_dimension_px), Image.Resampling.LANCZOS)

            # Copy pixels into a fresh image to strip all residual EXIF/ICC/comment metadata
            clean_image = Image.new("RGB", rgb_image.size)
            clean_image.paste(rgb_image)

            output_buffer = BytesIO()
            clean_image.save(output_buffer, format="JPEG", quality=88, optimize=True)
            normalized_bytes = output_buffer.getvalue()
            final_width, final_height = clean_image.size

    except ImageValidationError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageValidationError(
            "A imagem excede o limite seguro de pixels (protecao contra decompression bomb)."
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError(
            "Arquivo de imagem invalido ou corrompido. Tente enviar outra fotografia."
        ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_max_pixels

    if len(normalized_bytes) > max_size_bytes:
        raise ImageValidationError("A imagem normalizada excedeu o limite maximo permitido.")

    return ProcessedImage(
        image_id=uuid.uuid4(),
        content=normalized_bytes,
        mime_type="image/jpeg",
        file_size=len(normalized_bytes),
        width=final_width,
        height=final_height,
        original_mime_type=detected_mime,
    )


def build_storage_path(*, user_id: uuid.UUID, analysis_id: uuid.UUID, image_id: uuid.UUID) -> str:
    """Build a deterministic, collision-free storage key containing zero user input."""
    return f"analyses/{user_id}/{analysis_id}/{image_id}.jpg"
