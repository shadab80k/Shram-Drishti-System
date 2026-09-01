"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import {
  api,
  canUpload,
  DOC_TYPES,
  type DocumentItem,
  type EstablishmentItem,
} from "@/lib/api";
import { ErrorBanner, StatusChip } from "@/components/ui";
import { UploadPanel } from "@/components/UploadPanel";

const DOC_TYPE_LABELS: Record<string, string> = {
  wage_register: "Wage Register",
  attendance_register: "Attendance Register",
  epf_statement: "EPF Statement",
  licence: "Licence",
  unknown: "Unknown",
};

export default function DocumentsPage() {
  const [items, setItems] = useState<DocumentItem[]>([]);
  const [establishments, setEstablishments] = useState<EstablishmentItem[]>([]);
  const [estFilter, setEstFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    setError(null);
    const params = new URLSearchParams({ limit: "200" });
    if (estFilter) params.set("establishment_id", estFilter);
    if (typeFilter) params.set("doc_type", typeFilter);
    api<{ items: DocumentItem[] }>(`/documents?${params}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message));
  }, [estFilter, typeFilter, reloadKey]);

  useEffect(() => {
    api<{ items: EstablishmentItem[] }>("/establishments?limit=500")
      .then((r) => setEstablishments(r.items))
      .catch(() => setEstablishments([]));
  }, []);

  const estCode = useCallback(
    (id: string) => establishments.find((e) => e.id === id)?.code ?? id,
    [establishments]
  );

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Documents</h1>
        <p className="text-sm text-slate-400">
          Original files are stored immutably with SHA-256 hashes; every extracted field keeps
          page-level evidence for inspector verification.
        </p>
      </header>

      {canUpload() ? (
        <UploadPanel onUploaded={() => setReloadKey((k) => k + 1)} />
      ) : (
        <p className="text-xs text-slate-600">
          Uploading is restricted to the admin role (RBAC permission: documents.upload).
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <select
          value={estFilter}
          onChange={(e) => setEstFilter(e.target.value)}
          aria-label="Filter by establishment"
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All establishments</option>
          {establishments.map((est) => (
            <option key={est.id} value={est.id}>
              {est.code} — {est.name}
            </option>
          ))}
        </select>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          aria-label="Filter by document type"
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All types</option>
          {DOC_TYPES.map((t) => (
            <option key={t} value={t}>
              {DOC_TYPE_LABELS[t] ?? t}
            </option>
          ))}
        </select>
        <span className="self-center text-sm text-slate-500">{items.length} documents</span>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="p-3">Title</th>
              <th className="p-3">Type</th>
              <th className="p-3">Establishment</th>
              <th className="p-3">Period</th>
              <th className="p-3">Status</th>
              <th className="p-3">SHA-256</th>
            </tr>
          </thead>
          <tbody>
            {items.map((d) => (
              <tr key={d.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                <td className="p-3">
                  <Link href={`/documents/${d.id}`} className="text-slate-200 hover:text-sky-300">
                    {d.title}
                  </Link>
                </td>
                <td className="p-3 text-slate-400">
                  {DOC_TYPE_LABELS[d.doc_type] ?? d.doc_type.replace(/_/g, " ")}
                </td>
                <td className="p-3">
                  <Link
                    href={`/establishments/${d.establishment_id}`}
                    className="font-mono text-xs text-sky-300 hover:underline"
                  >
                    {estCode(d.establishment_id)}
                  </Link>
                </td>
                <td className="p-3 text-slate-400">{d.period || "—"}</td>
                <td className="p-3">
                  <StatusChip status={d.status} />
                </td>
                <td className="p-3 font-mono text-xs text-slate-500">{d.sha256.slice(0, 12)}…</td>
              </tr>
            ))}
            {items.length === 0 && !error && (
              <tr>
                <td colSpan={6} className="p-6 text-center text-sm text-slate-500">
                  No documents match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
