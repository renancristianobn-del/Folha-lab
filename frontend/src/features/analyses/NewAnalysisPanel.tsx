"use client";

import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import {
  UploadCloud,
  X,
  Camera,
  Sun,
  Focus,
  Maximize2,
  Loader2,
  AlertTriangle,
} from "lucide-react";
import { ApiClientError } from "@/services/auth";
import { uploadPlantAnalysis } from "@/services/analyses";
import type { AnalysisImageType, PlantAnalysisDetail } from "@/types/analysis";

const ALLOWED_CLIENT_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const ALLOWED_CLIENT_EXTENSIONS = /\.(jpe?g|png|webp)$/i;
const MAX_CLIENT_SIZE_BYTES = 10 * 1024 * 1024;

const IMAGE_TYPE_OPTIONS: Array<{ value: AnalysisImageType; label: string }> = [
  { value: "leaf", label: "Folha em detalhe" },
  { value: "whole_plant", label: "Planta inteira" },
  { value: "flower", label: "Flor" },
  { value: "fruit", label: "Fruto" },
  { value: "stem", label: "Caule / ramo" },
  { value: "soil", label: "Solo / substrato" },
  { value: "environment", label: "Ambiente de cultivo" },
];

const PHOTO_TIPS = [
  { icon: Focus, text: "Folhas em foco e sem tremido" },
  { icon: Sun, text: "Boa iluminação natural difusa" },
  { icon: Camera, text: "Imagem sem obstruções na frente da planta" },
  { icon: Maximize2, text: "Fotografia da planta inteira quando possível" },
];

interface NewAnalysisPanelProps {
  onAnalysisCreated: (detail: PlantAnalysisDetail) => void;
}

export function NewAnalysisPanel({ onAnalysisCreated }: NewAnalysisPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const isSubmittingRef = useRef(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [imageType, setImageType] = useState<AnalysisImageType>("leaf");
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  function applyFile(file: File | null) {
    setValidationError(null);
    setUploadError(null);

    if (!file) return;

    const hasAllowedType = file.type
      ? ALLOWED_CLIENT_TYPES.has(file.type)
      : ALLOWED_CLIENT_EXTENSIONS.test(file.name);

    if (!hasAllowedType) {
      setValidationError("Formato não suportado. Selecione uma imagem JPEG, PNG ou WebP.");
      return;
    }

    if (file.size <= 0 || file.size > MAX_CLIENT_SIZE_BYTES) {
      setValidationError("O arquivo deve ter entre 1 byte e 10 MB.");
      return;
    }

    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }

    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    applyFile(file);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0] ?? null;
    applyFile(file);
  }

  function handleClear() {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(null);
    setPreviewUrl(null);
    setValidationError(null);
    setUploadError(null);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmittingRef.current) {
      return;
    }
    if (!selectedFile) {
      setValidationError("Selecione uma fotografia antes de iniciar a análise.");
      return;
    }

    isSubmittingRef.current = true;
    setIsUploading(true);
    setUploadError(null);
    try {
      const detail = await uploadPlantAnalysis(selectedFile, imageType);
      handleClear();
      onAnalysisCreated(detail);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setUploadError(err.message);
      } else if (err instanceof Error && err.message.trim()) {
        setUploadError(`Falha inesperada ao enviar a imagem: ${err.message}`);
      } else {
        setUploadError(
          "Falha inesperada ao processar a solicitação. Recarregue a página e tente novamente."
        );
      }
    } finally {
      isSubmittingRef.current = false;
      setIsUploading(false);
    }
  }

  return (
    <div className="rounded-2xl border border-graphite-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-semibold text-forest-950">Nova análise botânica</h2>
        <p className="text-sm text-graphite-600">
          Envie uma fotografia para validação segura, remoção de metadados EXIF, identificação
          botânica e triagem visual estruturada.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="mt-5 space-y-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`relative rounded-2xl border-2 border-dashed p-6 transition ${
            isDragging
              ? "border-leaf-600 bg-leaf-100/50"
              : "border-graphite-200 bg-graphite-50/70 hover:border-leaf-500/70"
          }`}
        >
          <input
            ref={inputRef}
            id="plant-photo-input"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={handleInputChange}
            disabled={isUploading}
            className="sr-only"
          />

          {previewUrl && selectedFile ? (
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <div className="relative h-44 w-full shrink-0 overflow-hidden rounded-xl border border-graphite-200 bg-white sm:w-52">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewUrl}
                  alt="Pré-visualização da fotografia selecionada"
                  className="h-full w-full object-cover"
                />
              </div>

              <div className="flex flex-1 flex-col justify-between gap-3">
                <div>
                  <p className="truncate text-sm font-semibold text-forest-950">
                    {selectedFile.name}
                  </p>
                  <p className="mt-0.5 text-xs text-graphite-500">
                    {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB · {selectedFile.type}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    disabled={isUploading}
                    className="rounded-xl border border-graphite-200 bg-white px-3.5 py-2 text-xs font-medium text-graphite-700 transition hover:border-forest-700 hover:text-forest-900 disabled:opacity-50"
                  >
                    Trocar foto
                  </button>
                  <button
                    type="button"
                    onClick={handleClear}
                    disabled={isUploading}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-700 transition hover:bg-red-100 disabled:opacity-50"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                    Remover imagem
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-6 text-center">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-leaf-100 text-forest-800">
                <UploadCloud className="h-6 w-6" aria-hidden="true" />
              </span>
              <p className="mt-3 text-sm font-medium text-forest-950">
                Arraste e solte sua fotografia aqui
              </p>
              <p className="mt-1 text-xs text-graphite-500">
                JPEG, PNG ou WebP · máximo de 10 MB · EXIF removido automaticamente
              </p>
              <label
                htmlFor="plant-photo-input"
                className="mt-4 cursor-pointer rounded-full bg-forest-800 px-5 py-2 text-xs font-medium text-white transition hover:bg-forest-900"
              >
                Selecionar arquivo
              </label>
            </div>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2 sm:items-end">
          <div className="space-y-1.5">
            <label
              htmlFor="analysis-image-type"
              className="block text-xs font-semibold uppercase tracking-wide text-graphite-600"
            >
              Tipo de registro fotográfico
            </label>
            <select
              id="analysis-image-type"
              value={imageType}
              onChange={(e) => setImageType(e.target.value as AnalysisImageType)}
              disabled={isUploading}
              className="w-full rounded-xl border border-graphite-200 bg-white px-3.5 py-2.5 text-sm text-graphite-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-leaf-100"
            >
              {IMAGE_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            disabled={!selectedFile || isUploading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-forest-800 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-forest-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isUploading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Analisando imagem e saúde visual...
              </>
            ) : (
              "Analisar fotografia"
            )}
          </button>
        </div>

        {isUploading && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-xl border border-leaf-500/30 bg-leaf-100/50 px-4 py-3 text-xs text-forest-900"
          >
            Validando fotografia, removendo EXIF, consultando taxonomia botânica e executando
            análise visual multimodal. Isso pode levar alguns segundos.
          </div>
        )}

        {(validationError || uploadError) && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{validationError ?? uploadError}</span>
          </div>
        )}

        <div className="rounded-xl border border-graphite-200/80 bg-graphite-50/70 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-forest-900">
            Boas práticas para fotografias
          </p>
          <div className="mt-2.5 grid gap-2.5 sm:grid-cols-2">
            {PHOTO_TIPS.map((tip) => {
              const Icon = tip.icon;
              return (
                <div key={tip.text} className="flex items-center gap-2 text-xs text-graphite-700">
                  <Icon className="h-3.5 w-3.5 shrink-0 text-leaf-600" aria-hidden="true" />
                  <span>{tip.text}</span>
                </div>
              );
            })}
          </div>
        </div>
      </form>
    </div>
  );
}
