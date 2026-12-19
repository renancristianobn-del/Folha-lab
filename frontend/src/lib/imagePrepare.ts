/**
 * Client-side mobile-safe image inspection, EXIF orientation normalization,
 * HEIC/HEIF browser-native conversion (when supported by the OS/browser such as iOS Safari),
 * and bounded JPEG downscaling to prevent cellular upload timeouts, 413 payload limits,
 * and mobile OS temporary camera handle eviction.
 */

export type DetectedImageFormat =
  | "image/jpeg"
  | "image/png"
  | "image/webp"
  | "image/heic";

export interface PreparedUploadImage {
  file: File;
  width: number | null;
  height: number | null;
  originalSizeBytes: number;
  preparedSizeBytes: number;
  wasNormalized: boolean;
  wasConvertedFromHeic: boolean;
}

const ALLOWED_DIRECT_MIMES = new Set(["image/jpeg", "image/png", "image/webp"]);
const HEIC_MIMES = new Set(["image/heic", "image/heif", "image/heic-sequence", "image/heif-sequence"]);
const HEIC_EXT_RE = /\.(heic|heif)$/i;
const DIRECT_EXT_RE = /\.(jpe?g|png|webp)$/i;

export const MAX_RAW_CLIENT_FILE_BYTES = 25 * 1024 * 1024; // Accept raw high-MP mobile camera shots before downscale
export const MAX_SERVER_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MOBILE_RESIZE_TRIGGER_BYTES = 1_800_000; // ~1.8 MB
export const MOBILE_MAX_DIMENSION_PX = 1920;
export const MOBILE_JPEG_QUALITY = 0.88;

const HEIF_BRANDS = new Set(["heic", "heix", "hevc", "hevx", "heim", "heis", "mif1", "msf1"]);

export class ClientImagePreparationError extends Error {
  readonly code: "unsupported_format" | "heic_unsupported" | "too_large" | "empty" | "decode_failed";

  constructor(
    message: string,
    code: "unsupported_format" | "heic_unsupported" | "too_large" | "empty" | "decode_failed"
  ) {
    super(message);
    this.name = "ClientImagePreparationError";
    this.code = code;
  }
}

async function readBlobAsArrayBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") {
    return await blob.arrayBuffer();
  }
  if (typeof FileReader !== "undefined") {
    return await new Promise<ArrayBuffer>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as ArrayBuffer);
      reader.onerror = () => reject(reader.error ?? new Error("FileReader failed"));
      reader.readAsArrayBuffer(blob);
    });
  }
  return await new Response(blob).arrayBuffer();
}

export async function detectMagicMime(file: File): Promise<DetectedImageFormat | null> {
  if (typeof file.slice !== "function" || file.size < 12) {
    return null;
  }
  try {
    const slice = file.slice(0, 16);
    const buffer = await readBlobAsArrayBuffer(slice);
    const bytes = new Uint8Array(buffer);
    if (bytes.length < 12) return null;

    // JPEG: FF D8 FF
    if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
      return "image/jpeg";
    }
    // PNG: 89 50 4E 47 0D 0A 1A 0A
    if (
      bytes[0] === 0x89 &&
      bytes[1] === 0x50 &&
      bytes[2] === 0x4e &&
      bytes[3] === 0x47 &&
      bytes[4] === 0x0d &&
      bytes[5] === 0x0a &&
      bytes[6] === 0x1a &&
      bytes[7] === 0x0a
    ) {
      return "image/png";
    }
    // WebP: RIFF....WEBP
    if (
      bytes[0] === 0x52 &&
      bytes[1] === 0x49 &&
      bytes[2] === 0x46 &&
      bytes[3] === 0x46 &&
      bytes[8] === 0x57 &&
      bytes[9] === 0x45 &&
      bytes[10] === 0x42 &&
      bytes[11] === 0x50
    ) {
      return "image/webp";
    }
    // HEIC / HEIF ISO BMFF: ....ftyp(heic|heix|mif1|msf1...)
    if (
      bytes[4] === 0x66 &&
      bytes[5] === 0x74 &&
      bytes[6] === 0x79 &&
      bytes[7] === 0x70
    ) {
      const brand = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]).toLowerCase();
      if (HEIF_BRANDS.has(brand)) {
        return "image/heic";
      }
    }
    return null;
  } catch {
    return null;
  }
}

function normalizedJpegName(originalName: string): string {
  const cleaned = (originalName || "folha").trim();
  const base = cleaned.replace(/\.[^/.]+$/, "") || "folha";
  return `${base}.jpg`;
}

async function renderToBoundedJpeg(
  file: File,
  maxDim: number,
  quality: number
): Promise<{ blob: Blob; width: number; height: number } | null> {
  if (typeof document === "undefined") {
    return null;
  }

  let bitmap: ImageBitmap | null = null;
  let imgEl: HTMLImageElement | null = null;
  let objectUrl: string | null = null;

  try {
    let sourceWidth = 0;
    let sourceHeight = 0;

    if (typeof createImageBitmap === "function") {
      try {
        bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
        sourceWidth = bitmap.width;
        sourceHeight = bitmap.height;
      } catch {
        bitmap = null;
      }
    }

    if (
      !bitmap &&
      typeof window !== "undefined" &&
      typeof window.Image !== "undefined" &&
      typeof URL !== "undefined" &&
      typeof URL.createObjectURL === "function"
    ) {
      objectUrl = URL.createObjectURL(file);
      imgEl = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new window.Image();
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = objectUrl!;
      });
      if (imgEl) {
        sourceWidth = imgEl.naturalWidth;
        sourceHeight = imgEl.naturalHeight;
      }
    }

    if (sourceWidth <= 0 || sourceHeight <= 0) {
      return null;
    }

    const scale = Math.min(1, maxDim / Math.max(sourceWidth, sourceHeight));
    const targetW = Math.max(1, Math.round(sourceWidth * scale));
    const targetH = Math.max(1, Math.round(sourceHeight * scale));

    const canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return null;
    }

    // White background for transparent PNG/WebP before JPEG export
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, targetW, targetH);

    if (bitmap) {
      ctx.drawImage(bitmap, 0, 0, targetW, targetH);
    } else if (imgEl) {
      ctx.drawImage(imgEl, 0, 0, targetW, targetH);
    }

    const blob = await new Promise<Blob | null>((resolve) => {
      if (typeof canvas.toBlob !== "function") {
        resolve(null);
        return;
      }
      canvas.toBlob((result) => resolve(result), "image/jpeg", quality);
    });
    if (!blob || blob.size === 0) {
      return null;
    }
    return { blob, width: targetW, height: targetH };
  } finally {
    if (bitmap && typeof bitmap.close === "function") {
      bitmap.close();
    }
    if (objectUrl) {
      URL.revokeObjectURL(objectUrl);
    }
  }
}

async function snapshotFileInMemory(file: File, fallbackMime: string): Promise<File> {
  // Materialize bytes into memory so mobile OS camera temp handles cannot be evicted
  // when the user opens the camera a second time for Fotografia B.
  try {
    const buf = await readBlobAsArrayBuffer(file);
    return new File([buf], file.name || "folha.jpg", {
      type: file.type || fallbackMime,
      lastModified: file.lastModified || Date.now(),
    });
  } catch {
    // Fall back to original File handle if reading fails in constrained environments
  }
  return file;
}

export async function prepareUploadImage(file: File): Promise<PreparedUploadImage> {
  if (!file || file.size <= 0) {
    throw new ClientImagePreparationError(
      "O arquivo selecionado está vazio. Escolha outra fotografia.",
      "empty"
    );
  }
  if (file.size > MAX_RAW_CLIENT_FILE_BYTES) {
    throw new ClientImagePreparationError(
      "A fotografia excede o limite bruto de 25 MB para processamento seguro no navegador.",
      "too_large"
    );
  }

  const magicMime = await detectMagicMime(file);
  const declaredType = (file.type || "").toLowerCase().trim();
  const isHeic =
    magicMime === "image/heic" ||
    HEIC_MIMES.has(declaredType) ||
    HEIC_EXT_RE.test(file.name);

  const isAllowedDirect =
    (magicMime !== null && ALLOWED_DIRECT_MIMES.has(magicMime)) ||
    ALLOWED_DIRECT_MIMES.has(declaredType) ||
    (!declaredType && DIRECT_EXT_RE.test(file.name));

  if (!isHeic && !isAllowedDirect) {
    throw new ClientImagePreparationError(
      "Formato não suportado. Utilize fotografias em JPEG, PNG ou WebP.",
      "unsupported_format"
    );
  }

  // Case 1: HEIC/HEIF -> attempt browser-native conversion (works on iOS Safari); fail honestly if unsupported
  if (isHeic) {
    const converted = await renderToBoundedJpeg(file, MOBILE_MAX_DIMENSION_PX, MOBILE_JPEG_QUALITY);
    if (!converted || converted.blob.size > MAX_SERVER_UPLOAD_BYTES) {
      throw new ClientImagePreparationError(
        "Seu navegador não suporta conversão direta de HEIC/HEIF. Selecione uma foto JPEG/PNG/WebP ou ative 'Mais Compatível' nas configurações da câmera do iOS.",
        "heic_unsupported"
      );
    }
    const jpegFile = new File([converted.blob], normalizedJpegName(file.name), {
      type: "image/jpeg",
      lastModified: Date.now(),
    });
    return {
      file: jpegFile,
      width: converted.width,
      height: converted.height,
      originalSizeBytes: file.size,
      preparedSizeBytes: jpegFile.size,
      wasNormalized: true,
      wasConvertedFromHeic: true,
    };
  }

  // Case 2: Large mobile camera JPEG/PNG/WebP -> resize + EXIF-orient to compact JPEG
  const shouldAttemptResize = file.size > MOBILE_RESIZE_TRIGGER_BYTES;
  if (shouldAttemptResize) {
    const resized = await renderToBoundedJpeg(file, MOBILE_MAX_DIMENSION_PX, MOBILE_JPEG_QUALITY);
    if (resized && resized.blob.size <= MAX_SERVER_UPLOAD_BYTES) {
      const normalizedFile = new File([resized.blob], normalizedJpegName(file.name), {
        type: "image/jpeg",
        lastModified: Date.now(),
      });
      return {
        file: normalizedFile,
        width: resized.width,
        height: resized.height,
        originalSizeBytes: file.size,
        preparedSizeBytes: normalizedFile.size,
        wasNormalized: true,
        wasConvertedFromHeic: false,
      };
    }
  }

  if (file.size > MAX_SERVER_UPLOAD_BYTES) {
    throw new ClientImagePreparationError(
      "O arquivo excede o limite máximo de 10 MB permitido pelo servidor.",
      "too_large"
    );
  }

  const effectiveMime = magicMime || declaredType || "image/jpeg";
  const safeCopy = await snapshotFileInMemory(file, effectiveMime);
  return {
    file: safeCopy,
    width: null,
    height: null,
    originalSizeBytes: file.size,
    preparedSizeBytes: safeCopy.size,
    wasNormalized: false,
    wasConvertedFromHeic: false,
  };
}
