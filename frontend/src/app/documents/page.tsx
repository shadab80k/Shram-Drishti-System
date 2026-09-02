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
import { ErrorBanner, StatusChip, TableSkeleton } from "@/components/ui";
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
  const [loaded, setLoaded] = useState(false);
  const [establishments, setEstablishments] = useState<EstablishmentItem[]>([]);
  const [estFilter, setEstFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    setError(null);
    setLoaded(false);
    const params = new URLSearchParams({ limit: "200" });
    if (estFilter) params.set("establishment_id", estFilter);
    if (typeFilter) params.set("doc_type", typeFilter);
    api<{ items: DocumentItem[] }>(`/documents?${params}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message))
      .finally(() => setLoaded(true));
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
    <div className="page-in space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">Evidence store</p>
        <h1 className="mt-1 text-[28px] font-bold tracking-tight text-[#101828] sm:text-3xl">
          Documents
        </h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-[#667085]">
          Original files are stored immutably with SHA-256 hashes; every extracted field keeps
          page-level evidence for inspector verification.
        </p>
      </header>

      {canUpload() ? (
        <UploadPanel onUploaded={() => setReloadKey((k) => k + 1)} />
      ) : (
        <p className="text-xs text-[#98a2b3]">
          Uploading is restricted to the admin role (RBAC permission: documents.upload).
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <label className="sr-only" htmlFor="doc-filter-est">Filter by establishment</label>
        <select
          id="doc-filter-est"
          value={estFilter}
          onChange={(e) => setEstFilter(e.target.value)}
          aria-label="Filter by establishment"
          className="field px-3 py-2 text-sm font-medium"
        >
          <option value="">All establishments</option>
          {establishments.map((est) => (
            <option key={est.id} value={est.id}>
              {est.code} — {est.name}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="doc-filter-type">Filter by document type</label>
        <select
          id="doc-filter-type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          aria-label="Filter by document type"
          className="field px-3 py-2 text-sm font-medium"
        >
          <option value="">All types</option>
          {DOC_TYPES.map((t) => (
            <option key={t} value={t}>
              {DOC_TYPE_LABELS[t] ?? t}
            </option>
          ))}
        </select>
        <span className="text-sm font-medium text-[#667085]">{items.length} documents</span>
      </div>

      {error && <ErrorBanner message={error} />}

      {!loaded && !error ? (
        <TableSkeleton rows={6} cols={6} />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#eef0f3] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                  <th className="px-5 py-2.5">Title</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Establishment</th>
                  <th className="px-3 py-2.5">Period</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {items.map((d) => (
                  <tr key={d.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3.5">
                      <Link href={`/documents/${d.id}`} className="font-medium text-[#101828] hover:text-[#0b57d0]">
                        {d.title}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5 text-[#667085]">
                      {DOC_TYPE_LABELS[d.doc_type] ?? d.doc_type.replace(/_/g, " ")}
                    </td>
                    <td className="px-3 py-3.5">
                      <Link
                        href={`/establishments/${d.establishment_id}`}
                        className="font-mono text-xs font-semibold text-[#0b57d0] hover:underline"
                      >
                        {estCode(d.establishment_id)}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5 text-[#667085]">{d.period || "—"}</td>
                    <td className="px-3 py-3.5">
                      <StatusChip status={d.status} />
                    </td>
                    <td className="px-3 py-3.5 font-mono text-xs text-[#98a2b3]">{d.sha256.slice(0, 12)}…</td>
                  </tr>
                ))}
                {items.length === 0 && !error && loaded && (
                  <tr>
                    <td colSpan={6} className="p-10 text-center text-sm text-[#98a2b3]">
                      No documents match the current filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
