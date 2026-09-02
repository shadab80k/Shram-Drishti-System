"use client";

/**
 * Upload panel — connects the browser to POST /api/v1/documents/upload.
 *
 * Client-side guards (type/extension + magic bytes + 25MB) are UX only; the
 * backend re-validates from actual bytes and its 403/413/415 remain
 * authoritative (audit B-1 contract).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  api,
  canUpload,
  DOC_TYPES,
  MAX_UPLOAD_BYTES,
  MAX_UPLOAD_MB,
  uploadDocument,
  type EstablishmentItem,
  type UploadResult,
} from "@/lib/api";
import { ErrorBanner } from "@/components/ui";

const DOC_TYPE_LABELS: Record<string, string> = {
  wage_register: "Wage Register",
  attendance_register: "Attendance Register",
  epf_statement: "EPF Statement",
  licence: "Licence",
  unknown: "Unknown",
};

/** Magic-number sniff client-side for instant feedback (backend re-checks). */
async function sniffMime(file: File): Promise<string | null> {
  const head = new Uint8Array(await file.slice(0, 8).arrayBuffer());
  const starts = (sig: number[]) => sig.every((b, i) => head[i] === b);
  if (starts([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) return "image/png";
  if (starts([0xff, 0xd8, 0xff])) return "image/jpeg";
  if (starts([0x25, 0x50, 0x44, 0x46])) return "application/pdf"; // %PDF-
  return null;
}

function friendlyError(e: unknown): string {
  const err = e as { code?: string; message?: string; status?: number };
  const message = err?.message ?? "";
  // non-ApiError failures (fetch/network) get a friendly generic message
  if (typeof err?.status !== "number") {
    return "Upload failed. Please check your connection and retry.";
  }
  switch (err.code) {
    case "upload_too_large":
      return `File is too large. Maximum size is ${MAX_UPLOAD_MB} MB.`;
    case "unsupported_media_type":
      return "Unsupported file type. Only PNG, JPEG and PDF are accepted.";
    case "upload_empty":
      return "The selected file is empty.";
    case "validation_error":
      return message;
    case "not_found":
      return "Selected establishment was not found. Refresh and try again.";
    case "forbidden":
      return "Your role does not have permission to upload documents.";
    case "unauthorized":
      return "Session token missing or invalid. Switch role and retry.";
    default:
      return message;
  }
}

interface Props {
  onUploaded: () => void; // parent refreshes the documents list
}

export function UploadPanel({ onUploaded }: Props) {
  const [establishments, setEstablishments] = useState<EstablishmentItem[]>([]);
  const [establishmentId, setEstablishmentId] = useState("");
  const [docType, setDocType] = useState<string>("wage_register");
  const [period, setPeriod] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<{ items: EstablishmentItem[] }>("/establishments?limit=500")
      .then((r) => {
        setEstablishments(r.items);
        if (r.items.length > 0) setEstablishmentId((cur) => cur || r.items[0].id);
      })
      .catch(() => setEstablishments([])); // selector stays empty; upload disabled
  }, []);

  const pickFile = useCallback(async (f: File | null) => {
    setFileError(null);
    setResult(null);
    setError(null);
    if (!f) return;
    if (f.size === 0) {
      setFileError("The selected file is empty.");
      setFile(null);
      return;
    }
    if (f.size > MAX_UPLOAD_BYTES) {
      setFileError(`File is too large (${(f.size / 1048576).toFixed(1)} MB). Maximum is ${MAX_UPLOAD_MB} MB.`);
      setFile(null);
      return;
    }
    const mime = await sniffMime(f);
    if (!mime) {
      setFileError("Unsupported file type. Only PNG, JPEG and PDF are accepted.");
      setFile(null);
      return;
    }
    setFile(f);
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      void pickFile(e.dataTransfer.files?.[0] ?? null);
    },
    [pickFile]
  );

  const submit = async () => {
    setFileError(null);
    setError(null);
    setResult(null);
    if (!file || !establishmentId) return;
    setBusy(true);
    try {
      const res = await uploadDocument({
        file,
        establishmentId,
        docType,
        period,
      });
      setResult(res);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      onUploaded();
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(false);
    }
  };

  if (!canUpload()) return null;

  const canSubmit = Boolean(file && establishmentId) && !busy;

  return (
    <section className="card p-5" aria-label="Upload documents">
      <h2 className="text-base font-semibold text-[#101828]">Upload Documents</h2>
      <p className="mt-1 text-xs text-[#98a2b3]">
        PNG, JPEG or PDF · max {MAX_UPLOAD_MB} MB · stored immutably with SHA-256
      </p>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <label className="block text-sm">
          <span className="mb-1 block text-xs font-medium text-[#667085]">Establishment</span>
          <select
            value={establishmentId}
            onChange={(e) => setEstablishmentId(e.target.value)}
            disabled={busy || establishments.length === 0}
            className="field w-full px-3 py-2 text-sm disabled:opacity-50"
          >
            {establishments.length === 0 && <option value="">No establishments</option>}
            {establishments.map((est) => (
              <option key={est.id} value={est.id}>
                {est.code} — {est.name}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">
          <span className="mb-1 block text-xs font-medium text-[#667085]">Document type</span>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            disabled={busy}
            className="field w-full px-3 py-2 text-sm disabled:opacity-50"
          >
            {DOC_TYPES.map((t) => (
              <option key={t} value={t}>
                {DOC_TYPE_LABELS[t] ?? t}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">
          <span className="mb-1 block text-xs font-medium text-[#667085]">
            Period <span className="text-[#98a2b3]">(optional)</span>
          </span>
          <input
            type="text"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            placeholder="e.g. 2025-Q1-M1"
            disabled={busy}
            className="field w-full px-3 py-2 text-sm disabled:opacity-50"
          />
        </label>
      </div>

      <div
        role="button"
        tabIndex={0}
        aria-label="Choose a file to upload, or drop it here"
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        className={`mt-4 cursor-pointer rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
          dragOver
            ? "border-[#0b57d0] bg-[#eaf1fd]"
            : fileError
              ? "border-red-400 bg-red-50"
              : "border-[#dadce0] bg-[#f8f9fc] hover:border-[#aab4c5] hover:bg-[#f2f4f7]"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".png,.jpg,.jpeg,.pdf"
          className="hidden"
          onChange={(e) => void pickFile(e.target.files?.[0] ?? null)}
          disabled={busy}
        />
        {file ? (
          <div>
            <p className="text-sm font-medium text-[#101828]">{file.name}</p>
            <p className="mt-1 text-xs text-[#667085]">
              {(file.size / 1024).toFixed(0)} KB · click to replace
            </p>
          </div>
        ) : (
          <div>
            <svg
              viewBox="0 0 24 24"
              className="mx-auto h-8 w-8 text-[#98a2b3]"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.5}
              aria-hidden="true"
            >
              <path d="M12 16V4m0 0L8 8m4-4 4 4" strokeLinecap="round" strokeLinejoin="round" />
              <path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" strokeLinecap="round" />
            </svg>
            <p className="mt-2 text-sm text-[#344054]">
              Drop a register page here, or{" "}
              <span className="font-medium text-[#0b57d0] underline">browse files</span>
            </p>
            <p className="mt-1 text-xs text-[#98a2b3]">PNG, JPEG or PDF · max {MAX_UPLOAD_MB} MB</p>
          </div>
        )}
      </div>

      {fileError && (
        <p role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {fileError}
        </p>
      )}
      {error && <div className="mt-3"><ErrorBanner message={error} /></div>}

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => void submit()}
          disabled={!canSubmit}
          className="rounded-lg bg-[#0b57d0] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#0a4cb3] disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Uploading…" : "Upload & Process"}
        </button>
        {busy && (
          <span role="status" className="text-xs text-[#667085]">
            Ingesting, hashing and running the processing pipeline…
          </span>
        )}
      </div>

      {result && (
        <div
          role="status"
          className={`mt-4 rounded-lg border px-4 py-3 text-sm ${
            result.duplicate
              ? "border-amber-200 bg-amber-50"
              : "border-green-200 bg-green-50"
          }`}
        >
          {result.duplicate ? (
            <p className="font-medium text-amber-800">
              Duplicate upload — identical file (same SHA-256) already on record. The original
              document was returned; nothing new was stored.
            </p>
          ) : (
            <p className="font-medium text-green-800">
              Upload successful — document ingested immutably and processed.
            </p>
          )}
          <dl className="mt-2 grid gap-x-6 gap-y-1 text-xs text-[#344054] sm:grid-cols-2">
            <div>
              <dt className="inline text-[#98a2b3]">Document ID: </dt>
              <dd className="inline font-mono">{result.id}</dd>
            </div>
            <div>
              <dt className="inline text-[#98a2b3]">Type: </dt>
              <dd className="inline">{(DOC_TYPE_LABELS[result.doc_type] ?? result.doc_type)}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="inline text-[#98a2b3]">SHA-256: </dt>
              <dd className="inline font-mono break-all">{result.sha256}</dd>
            </div>
            <div>
              <dt className="inline text-[#98a2b3]">Status: </dt>
              <dd className="inline">{result.status}</dd>
            </div>
            {result.processing_run && (
              <div>
                <dt className="inline text-[#98a2b3]">Processing run: </dt>
                <dd className="inline font-mono">
                  {result.processing_run.version} ({result.processing_run.status})
                </dd>
              </div>
            )}
          </dl>
          <Link
            href={`/documents/${result.id}`}
            className="mt-2 inline-block text-sm font-medium text-[#0b57d0] hover:underline"
          >
            Open document viewer →
          </Link>
        </div>
      )}
    </section>
  );
}
