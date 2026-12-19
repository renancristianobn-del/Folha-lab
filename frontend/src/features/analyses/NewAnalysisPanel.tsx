"use client";

import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Focus,
  HelpCircle,
  Loader2,
  Maximize2,
  Sun,
  UploadCloud,
  X,
} from "lucide-react";
import {
  ClientImagePreparationError,
  MAX_RAW_CLIENT_FILE_BYTES,
  MOBILE_RESIZE_TRIGGER_BYTES,
  prepareUploadImage,
} from "@/lib/imagePrepare";
import { ApiClientError } from "@/services/auth";
import { uploadPlantAnalysis } from "@/services/analyses";
import type { PlantAnalysisDetail } from "@/types/analysis";

const ALLOWED_CLIENT_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
]);
const ALLOWED_CLIENT_EXTENSIONS = /\.(jpe?g|png|webp|heic|heif)$/i;
const HEIC_TYPES_OR_EXT = /(image\/hei[cf]|\.(heic|heif)$)/i;
const RECOMMENDED_MIN_PX = 600;

interface PhotoSlotState {
  file: File | null;
  previewUrl: string | null;
  dimensions: { width: number; height: number } | null;
  qualityWarning: string | null;
  optimizationNote: string | null;
  isPreparing: boolean;
  error: string | null;
  isDragging: boolean;
}

const EMPTY_SLOT: PhotoSlotState = {
  file: null,
  previewUrl: null,
  dimensions: null,
  qualityWarning: null,
  optimizationNote: null,
  isPreparing: false,
  error: null,
  isDragging: false,
};

const MULTIMODAL_PIPELINE_STAGES = [
  {
    code: "Etapa A",
    label: "Caracterização morfológica",
    detail: "Validação das duas fotos, formato foliar, nervuras, margens e porte",
  },
  {
    code: "Etapa B",
    label: "Detecção de alterações visuais",
    detail: "Observação objetiva de manchas, clorose, necrose e danos foliares",
  },
  {
    code: "Etapa C",
    label: "Avaliação fitossanitária",
    detail: "Cruzamento Pl@ntNet + GBIF + hipóteses compatíveis e evidências contrárias",
  },
  {
    code: "Etapa D",
    label: "Contexto nutricional e consolidação",
    detail: "Referências científicas da espécie, limitações e relatório final",
  },
];

function generateIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `fl-${crypto.randomUUID()}`;
  }
  return `fl-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function probeImageDimensions(
  objectUrl: string
): Promise<{ width: number; height: number } | null> {
  if (typeof window === "undefined" || typeof window.Image === "undefined") {
    return Promise.resolve(null);
  }
  return new Promise((resolve) => {
    const img = new window.Image();
    img.onload = () => resolve({ width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => resolve(null);
    img.src = objectUrl;
  });
}

interface NewAnalysisPanelProps {
  onAnalysisCreated: (detail: PlantAnalysisDetail) => void;
}

export function NewAnalysisPanel({ onAnalysisCreated }: NewAnalysisPanelProps) {
  const detailInputRef = useRef<HTMLInputElement | null>(null);
  const overviewInputRef = useRef<HTMLInputElement | null>(null);
  const isSubmittingRef = useRef(false);

  const [detailSlot, setDetailSlot] = useState<PhotoSlotState>(EMPTY_SLOT);
  const [overviewSlot, setOverviewSlot] = useState<PhotoSlotState>(EMPTY_SLOT);
  const [showSpeciesHint, setShowSpeciesHint] = useState(false);
  const [declaredCommonName, setDeclaredCommonName] = useState("");
  const [declaredScientificName, setDeclaredScientificName] = useState("");
  const [declaredCultivar, setDeclaredCultivar] = useState("");

  const [formError, setFormError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => generateIdempotencyKey());

  useEffect(() => {
    return () => {
      if (detailSlot.previewUrl) URL.revokeObjectURL(detailSlot.previewUrl);
    };
  }, [detailSlot.previewUrl]);

  useEffect(() => {
    return () => {
      if (overviewSlot.previewUrl) URL.revokeObjectURL(overviewSlot.previewUrl);
    };
  }, [overviewSlot.previewUrl]);

  useEffect(() => {
    if (!isUploading) {
      setElapsedSeconds(0);
      return;
    }
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [isUploading]);

  function validateFileFast(file: File): string | null {
    const declaredType = (file.type || "").toLowerCase().trim();
    // Allow empty type + extensionless Android content:// files to proceed to magic-byte inspection
    const hasExtension = /\.[^/.]+$/.test(file.name || "");
    const hasAllowedType = declaredType
      ? ALLOWED_CLIENT_TYPES.has(declaredType)
      : !hasExtension || ALLOWED_CLIENT_EXTENSIONS.test(file.name);
    if (!hasAllowedType) {
      return "Formato não suportado. Utilize JPEG, PNG ou WebP.";
    }
    if (file.size <= 0 || file.size > MAX_RAW_CLIENT_FILE_BYTES) {
      return "O arquivo deve ter entre 1 byte e 25 MB.";
    }
    return null;
  }

  function applySlotFile(slot: "detail" | "overview", file: File | null) {
    setFormError(null);
    const setter = slot === "detail" ? setDetailSlot : setOverviewSlot;

    if (!file) return;

    const fastErr = validateFileFast(file);
    if (fastErr) {
      setter((prev) => ({ ...prev, error: fastErr, isDragging: false, isPreparing: false }));
      return;
    }

    const declaredType = (file.type || "").toLowerCase().trim();
    const needsAsyncPreparation =
      file.size > MOBILE_RESIZE_TRIGGER_BYTES ||
      !declaredType ||
      HEIC_TYPES_OR_EXT.test(declaredType) ||
      HEIC_TYPES_OR_EXT.test(file.name || "");

    if (!needsAsyncPreparation) {
      const previewUrl = URL.createObjectURL(file);
      setIdempotencyKey(generateIdempotencyKey());
      setter((prev) => {
        if (prev.previewUrl) URL.revokeObjectURL(prev.previewUrl);
        return {
          file,
          previewUrl,
          dimensions: null,
          qualityWarning: null,
          optimizationNote: null,
          isPreparing: false,
          error: null,
          isDragging: false,
        };
      });

      // Snapshot bytes in memory in background so mobile OS camera handles are never evicted
      void prepareUploadImage(file)
        .then((prepared) => {
          setter((prev) =>
            prev.previewUrl === previewUrl ? { ...prev, file: prepared.file } : prev
          );
        })
        .catch(() => {
          // Keep validated file if background snapshot fails
        });

      void probeImageDimensions(previewUrl).then((dims) => {
        if (!dims) return;
        const minSide = Math.min(dims.width, dims.height);
        const warning =
          minSide > 0 && minSide < RECOMMENDED_MIN_PX
            ? `Resolução baixa (${dims.width}×${dims.height} px). Recomenda-se ao menos 800 px para melhor identificação.`
            : null;
        setter((prev) =>
          prev.previewUrl === previewUrl
            ? { ...prev, dimensions: dims, qualityWarning: warning }
            : prev
        );
      });
      return;
    }

    // Large mobile camera shot, extensionless Android URI, or HEIC/HEIF -> prepare safely before submit
    setter((prev) => ({
      ...prev,
      isPreparing: true,
      error: null,
      optimizationNote: null,
      isDragging: false,
    }));

    void prepareUploadImage(file)
      .then((prepared) => {
        const previewUrl = URL.createObjectURL(prepared.file);
        setIdempotencyKey(generateIdempotencyKey());
        const dims =
          prepared.width && prepared.height
            ? { width: prepared.width, height: prepared.height }
            : null;
        const note = prepared.wasConvertedFromHeic
          ? `Convertida de HEIC para JPEG (${Math.max(1, Math.round(prepared.preparedSizeBytes / 1024))} KB)`
          : prepared.wasNormalized
            ? `Otimizada para envio móvel (${Math.max(1, Math.round(prepared.preparedSizeBytes / 1024))} KB)`
            : null;
        setter((prev) => {
          if (prev.previewUrl) URL.revokeObjectURL(prev.previewUrl);
          return {
            file: prepared.file,
            previewUrl,
            dimensions: dims,
            qualityWarning: null,
            optimizationNote: note,
            isPreparing: false,
            error: null,
            isDragging: false,
          };
        });
        if (!dims) {
          void probeImageDimensions(previewUrl).then((probed) => {
            if (!probed) return;
            const minSide = Math.min(probed.width, probed.height);
            const warning =
              minSide > 0 && minSide < RECOMMENDED_MIN_PX
                ? `Resolução baixa (${probed.width}×${probed.height} px). Recomenda-se ao menos 800 px para melhor identificação.`
                : null;
            setter((prev) =>
              prev.previewUrl === previewUrl
                ? { ...prev, dimensions: probed, qualityWarning: warning }
                : prev
            );
          });
        }
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof ClientImagePreparationError
            ? err.message
            : "Não foi possível preparar a fotografia selecionada. Tente novamente com JPEG, PNG ou WebP.";
        setter((prev) => ({
          ...prev,
          file: null,
          isPreparing: false,
          error: msg,
        }));
      });
  }

  function clearSlot(slot: "detail" | "overview") {
    const setter = slot === "detail" ? setDetailSlot : setOverviewSlot;
    const ref = slot === "detail" ? detailInputRef : overviewInputRef;
    setter((prev) => {
      if (prev.previewUrl) URL.revokeObjectURL(prev.previewUrl);
      return EMPTY_SLOT;
    });
    if (ref.current) ref.current.value = "";
    setIdempotencyKey(generateIdempotencyKey());
  }

  function resetAll() {
    clearSlot("detail");
    clearSlot("overview");
    setDeclaredCommonName("");
    setDeclaredScientificName("");
    setDeclaredCultivar("");
    setFormError(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmittingRef.current) return;

    if (!detailSlot.file || !overviewSlot.file) {
      setFormError(
        "Envie as duas fotografias da mesma planta (Fotografia A — Detalhamento e Fotografia B — Visão geral) para iniciar a análise."
      );
      return;
    }

    isSubmittingRef.current = true;
    setIsUploading(true);
    setFormError(null);
    setElapsedSeconds(0);

    try {
      const detail = await uploadPlantAnalysis({
        detailImage: detailSlot.file,
        overviewImage: overviewSlot.file,
        userDeclaredCommonName: declaredCommonName,
        userDeclaredScientificName: declaredScientificName,
        userDeclaredCultivar: declaredCultivar,
        idempotencyKey,
      });
      resetAll();
      onAnalysisCreated(detail);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setFormError(err.message);
      } else if (err instanceof Error && err.message.trim()) {
        setFormError(`Falha inesperada ao enviar as imagens: ${err.message}`);
      } else {
        setFormError(
          "Falha inesperada ao processar a solicitação. Recarregue a página e tente novamente."
        );
      }
    } finally {
      isSubmittingRef.current = false;
      setIsUploading(false);
    }
  }

  function renderUploadSlot(params: {
    slotKey: "detail" | "overview";
    inputId: string;
    inputRef: React.RefObject<HTMLInputElement | null>;
    state: PhotoSlotState;
    badge: string;
    title: string;
    description: string;
    framingHints: string[];
  }) {
    const { slotKey, inputId, inputRef, state, badge, title, description, framingHints } = params;
    const setter = slotKey === "detail" ? setDetailSlot : setOverviewSlot;

    const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
      applySlotFile(slotKey, e.target.files?.[0] ?? null);
    };

    const handleDrop = (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      applySlotFile(slotKey, e.dataTransfer.files?.[0] ?? null);
    };

    return (
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setter((prev) => ({ ...prev, isDragging: true }));
        }}
        onDragLeave={() => setter((prev) => ({ ...prev, isDragging: false }))}
        onDrop={handleDrop}
        className={`flex flex-col justify-between rounded-2xl border-2 border-dashed p-4 transition ${
          state.isDragging
            ? "border-leaf-600 bg-leaf-100/50"
            : state.file
              ? "border-leaf-600/50 bg-white"
              : "border-graphite-200 bg-graphite-50/60 hover:border-leaf-500/70"
        }`}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.jpg,.jpeg,.png,.webp,.heic,.heif"
          onChange={handleChange}
          disabled={isUploading || state.isPreparing}
          className="sr-only"
        />

        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-forest-900/5 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-forest-900">
              {slotKey === "detail" ? (
                <Focus className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
              )}
              {badge}
            </span>
            {state.file ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Pronta
              </span>
            ) : (
              <span className="text-[11px] font-medium text-graphite-400">Obrigatória</span>
            )}
          </div>

          <h3 className="mt-2 text-sm font-semibold text-forest-950">{title}</h3>
          <p className="mt-0.5 text-xs leading-relaxed text-graphite-600">{description}</p>
        </div>

        {state.previewUrl && state.file ? (
          <div className="mt-3 space-y-2.5">
            <div className="relative h-40 w-full overflow-hidden rounded-xl border border-graphite-200 bg-graphite-50">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={state.previewUrl}
                alt={`Pré-visualização — ${title}`}
                className="h-full w-full object-cover"
              />
            </div>

            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="min-w-0">
                <p className="truncate font-medium text-forest-950">{state.file.name}</p>
                <p className="text-[11px] text-graphite-500">
                  {(state.file.size / (1024 * 1024)).toFixed(2)} MB
                  {state.dimensions
                    ? ` · ${state.dimensions.width}×${state.dimensions.height} px`
                    : ""}
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  disabled={isUploading}
                  className="rounded-lg border border-graphite-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-graphite-700 transition hover:border-forest-700 hover:text-forest-900 disabled:opacity-50"
                >
                  Trocar
                </button>
                <button
                  type="button"
                  onClick={() => clearSlot(slotKey)}
                  disabled={isUploading}
                  aria-label={`Remover ${title}`}
                  className="inline-flex items-center rounded-lg border border-red-200 bg-red-50 p-1.5 text-red-700 transition hover:bg-red-100 disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>

            {state.optimizationNote && (
              <p className="rounded-lg bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-900">
                {state.optimizationNote}
              </p>
            )}

            {state.qualityWarning && (
              <div className="flex items-start gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-900">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{state.qualityWarning}</span>
              </div>
            )}
          </div>
        ) : state.isPreparing ? (
          <div className="mt-3 flex flex-col items-center justify-center rounded-xl border border-leaf-500/30 bg-leaf-100/30 px-3 py-8 text-center">
            <Loader2 className="h-5 w-5 animate-spin text-forest-800" aria-hidden="true" />
            <p className="mt-2 text-xs font-medium text-forest-950">
              Otimizando fotografia para envio...
            </p>
          </div>
        ) : (
          <div className="mt-3 flex flex-col items-center rounded-xl border border-graphite-200/70 bg-white/80 px-3 py-4 text-center">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-leaf-100 text-forest-800">
              <UploadCloud className="h-4 w-4" aria-hidden="true" />
            </span>
            <ul className="mt-2 space-y-0.5 text-[11px] text-graphite-600">
              {framingHints.map((hint) => (
                <li key={hint}>• {hint}</li>
              ))}
            </ul>
            <label
              htmlFor={inputId}
              className="mt-3 cursor-pointer rounded-full bg-forest-800 px-4 py-1.5 text-xs font-medium text-white transition hover:bg-forest-900"
            >
              Selecionar {badge}
            </label>
          </div>
        )}

        {state.error && (
          <p role="alert" className="mt-2 text-xs font-medium text-red-700">
            {state.error}
          </p>
        )}
      </div>
    );
  }

  const readyToSubmit =
    Boolean(detailSlot.file && overviewSlot.file) &&
    !isUploading &&
    !detailSlot.isPreparing &&
    !overviewSlot.isPreparing;

  return (
    <div className="rounded-2xl border border-graphite-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-forest-950">Nova análise botânica guiada</h2>
          <p className="text-xs text-graphite-600 sm:text-sm">
            Envie duas fotografias complementares da <strong>mesma planta</strong> para reconciliação
            taxonômica, consulta científica e análise multimodal em 4 etapas.
          </p>
        </div>
        <div className="inline-flex w-fit items-center gap-1.5 rounded-full border border-graphite-200 bg-graphite-50 px-3 py-1 text-[11px] font-medium text-graphite-700">
          <Sun className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
          Luz natural · EXIF removido
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <div className="grid gap-4 md:grid-cols-2">
          {renderUploadSlot({
            slotKey: "detail",
            inputId: "plant-detail-input",
            inputRef: detailInputRef,
            state: detailSlot,
            badge: "Fotografia A",
            title: "Detalhamento foliar e sintomas",
            description: "Foto aproximada em foco destacando superfície, nervuras, margens e alterações.",
            framingHints: [
              "Folhas nítidas ocupando boa parte do quadro",
              "Destaque manchas, clorose, bordas ou sinais de pragas",
            ],
          })}

          {renderUploadSlot({
            slotKey: "overview",
            inputId: "plant-overview-input",
            inputRef: overviewInputRef,
            state: overviewSlot,
            badge: "Fotografia B",
            title: "Visão geral da planta e contexto",
            description: "Foto mais aberta mostrando porte, disposição foliar, caule, vaso/solo e ambiente.",
            framingHints: [
              "Planta inteira e arquitetura vegetativa visíveis",
              "Inclua substrato ou recipiente quando possível",
            ],
          })}
        </div>

        {/* Optional User Hypothesis ("Você sabe qual é a planta?") */}
        <div className="rounded-xl border border-graphite-200 bg-graphite-50/70 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setShowSpeciesHint((prev) => !prev)}
              aria-expanded={showSpeciesHint}
              className="inline-flex items-center gap-2 text-left text-xs font-semibold text-forest-950 hover:text-forest-800"
            >
              <HelpCircle className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              <span>Você sabe qual é a planta? (opcional)</span>
            </button>
            <span className="text-[11px] text-graphite-500">
              Usado apenas como hipótese contextual — nunca força o resultado visual
            </span>
          </div>

          {showSpeciesHint && (
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <label
                  htmlFor="declared-common-name"
                  className="block text-[11px] font-semibold text-graphite-700"
                >
                  Nome popular
                </label>
                <input
                  id="declared-common-name"
                  type="text"
                  value={declaredCommonName}
                  onChange={(e) => setDeclaredCommonName(e.target.value)}
                  disabled={isUploading}
                  maxLength={160}
                  placeholder="Ex.: Alface americana"
                  className="w-full rounded-xl border border-graphite-200 bg-white px-3 py-2 text-xs text-graphite-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-leaf-100"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="declared-scientific-name"
                  className="block text-[11px] font-semibold text-graphite-700"
                >
                  Nome científico
                </label>
                <input
                  id="declared-scientific-name"
                  type="text"
                  value={declaredScientificName}
                  onChange={(e) => setDeclaredScientificName(e.target.value)}
                  disabled={isUploading}
                  maxLength={200}
                  placeholder="Ex.: Lactuca sativa"
                  className="w-full rounded-xl border border-graphite-200 bg-white px-3 py-2 text-xs italic text-graphite-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-leaf-100"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="declared-cultivar"
                  className="block text-[11px] font-semibold text-graphite-700"
                >
                  Variedade ou cultivar
                </label>
                <input
                  id="declared-cultivar"
                  type="text"
                  value={declaredCultivar}
                  onChange={(e) => setDeclaredCultivar(e.target.value)}
                  disabled={isUploading}
                  maxLength={120}
                  placeholder="Ex.: Grandes Lagos"
                  className="w-full rounded-xl border border-graphite-200 bg-white px-3 py-2 text-xs text-graphite-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-leaf-100"
                />
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2 text-xs text-graphite-500">
            <Camera className="h-4 w-4 shrink-0 text-leaf-600" aria-hidden="true" />
            <span>JPEG, PNG ou WebP · máx. 10 MB por foto · 2 fotos obrigatórias</span>
          </div>

          <button
            type="submit"
            disabled={!readyToSubmit}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-forest-800 px-6 py-2.5 text-sm font-medium text-white transition hover:bg-forest-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isUploading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Processando par fotográfico...
              </>
            ) : (
              "Analisar fotografias"
            )}
          </button>
        </div>

        {isUploading && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-xl border border-leaf-500/30 bg-leaf-100/40 p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-forest-950">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-forest-800" aria-hidden="true" />
                <span>Processando análise multimodal no servidor (4 etapas em andamento)...</span>
              </div>
              <span className="rounded-full bg-white/80 px-2.5 py-0.5 text-[11px] font-medium text-graphite-700">
                Tempo decorrido: {elapsedSeconds}s
              </span>
            </div>
            <p className="mt-1.5 text-[11px] text-graphite-600">
              As etapas abaixo são consolidadas em conjunto pelo servidor e só serão marcadas como
              concluídas quando o relatório completo retornar.{" "}
              {elapsedSeconds >= 12
                ? "A avaliação multimodal das duas fotografias pode levar até cerca de 60 segundos; mantenha esta página aberta."
                : "Aguarde — não é necessário reenviar as fotografias."}
            </p>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {MULTIMODAL_PIPELINE_STAGES.map((stage) => (
                <div
                  key={stage.code}
                  className="rounded-lg border border-leaf-500/20 bg-white/80 px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold text-forest-950">
                      {stage.code} · {stage.label}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[10px] font-medium text-graphite-500">
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-leaf-600" />
                      Em processamento
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-graphite-600">{stage.detail}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {formError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{formError}</span>
          </div>
        )}
      </form>
    </div>
  );
}
