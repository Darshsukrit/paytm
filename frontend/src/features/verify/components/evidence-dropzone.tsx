"use client";

import * as React from "react";
import { FileImage, FileText, Trash2, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { validateEvidenceUploadFile } from "@/lib/validation/verify";

interface EvidenceDropzoneProps {
  file: File | null;
  onFileChange: (file: File | null) => void;
  uploadProgress?: number | null;
  uploadError?: string | null;
  disabled?: boolean;
}

export function EvidenceDropzone({
  file,
  onFileChange,
  uploadProgress,
  uploadError,
  disabled,
}: EvidenceDropzoneProps) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = React.useState(false);
  const [validationError, setValidationError] = React.useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!file || !file.type.startsWith("image/")) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const handleSelectFile = (candidate: File | undefined) => {
    if (!candidate) return;
    const check = validateEvidenceUploadFile(candidate);
    if (!check.valid) {
      setValidationError(check.error || "Invalid file.");
      onFileChange(null);
      return;
    }
    setValidationError(null);
    onFileChange(candidate);
  };

  return (
    <div className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          if (!disabled) handleSelectFile(e.dataTransfer.files[0]);
        }}
        className={`rounded-xl border border-dashed p-5 text-center transition-colors ${
          dragActive
            ? "border-[#1D6FE8] bg-blue-50/50"
            : "border-slate-300 bg-slate-50/60"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          aria-label="Upload supporting screenshot"
          accept="image/png,image/jpeg,image/gif,application/pdf"
          className="hidden"
          disabled={disabled}
          onChange={(e) => handleSelectFile(e.target.files?.[0])}
        />

        {!file ? (
          <div className="space-y-2">
            <UploadCloud className="mx-auto h-7 w-7 text-slate-400" />
            <div className="text-sm text-slate-700">
              <button
                type="button"
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
                className="font-medium text-[#1D6FE8] hover:underline"
              >
                Choose a file
              </button>{" "}
              or drag and drop
            </div>
            <p className="text-xs text-slate-500">
              PNG, JPEG, GIF, or PDF up to 10 MiB. Supporting evidence only —
              never proof of payment.
            </p>
          </div>
        ) : (
          <div className="flex items-center justify-between gap-4 text-left">
            <div className="flex min-w-0 items-center gap-3">
              {previewUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={previewUrl}
                  alt={file.name}
                  className="h-14 w-14 rounded-lg border border-slate-200 object-cover"
                />
              ) : file.type === "application/pdf" ? (
                <div className="flex h-12 w-12 items-center justify-center rounded-lg border border-slate-200 bg-white">
                  <FileText className="h-5 w-5 text-slate-600" />
                </div>
              ) : (
                <div className="flex h-12 w-12 items-center justify-center rounded-lg border border-slate-200 bg-white">
                  <FileImage className="h-5 w-5 text-slate-600" />
                </div>
              )}
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-slate-900">
                  {file.name}
                </p>
                <p className="font-mono text-xs text-slate-500">
                  {file.type || "unknown"} · {(file.size / 1024).toFixed(1)} KB
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
              >
                Replace
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={disabled}
                onClick={() => {
                  setValidationError(null);
                  onFileChange(null);
                  if (inputRef.current) inputRef.current.value = "";
                }}
                aria-label="Remove file"
              >
                <Trash2 className="h-4 w-4 text-rose-600" />
              </Button>
            </div>
          </div>
        )}
      </div>

      {typeof uploadProgress === "number" ? (
        <div className="space-y-1">
          <div className="flex justify-between text-xs text-slate-600">
            <span>Uploading evidence...</span>
            <span className="font-mono">{uploadProgress}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full bg-[#1D6FE8] transition-all"
              style={{ width: `${uploadProgress}%` }}
            />
          </div>
        </div>
      ) : null}

      {validationError || uploadError ? (
        <p role="alert" className="text-xs text-rose-600">
          {validationError || uploadError}
        </p>
      ) : null}
    </div>
  );
}
