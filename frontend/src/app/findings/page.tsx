"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type FindingListItem } from "@/lib/api";
import { ErrorBanner, SeverityChip, StatusChip, TableSkeleton } from "@/components/ui";

const TYPES = [
  "cross_doc_mismatch",
  "missing_document",
  "missing_field",
  "numeric_inconsistency",
  "repeated_issue",
  "duplicate_record",
  "date_inconsistency",
  "pattern_anomaly",
];

const STATUSES = ["new", "under_review", "verified", "dismissed", "resolved"];

export default function FindingsPage() {
  const [items, setItems] = useState<FindingListItem[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    const params = new URLSearchParams({ limit: "1000" });
    if (typeFilter) params.set("finding_type", typeFilter);
    if (statusFilter) params.set("status", statusFilter);
    setLoaded(false);
    api<{ items: FindingListItem[] }>(`/findings?${params}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message))
      .finally(() => setLoaded(true));
  }, [typeFilter, statusFilter]);

  return (
    <div className="page-in space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">Verification queue</p>
        <h1 className="mt-1 text-[28px] font-bold tracking-tight text-[#101828] sm:text-3xl">
          Findings
        </h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-[#667085]">
          Potential compliance gaps and anomalies — every item requires inspector verification
          before any action. Nothing here is a legal conclusion.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-3">
        <label className="sr-only" htmlFor="filter-type">Filter by finding type</label>
        <select
          id="filter-type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="field px-3 py-2 text-sm font-medium"
        >
          <option value="">All types</option>
          {TYPES.map((t) => (
            <option key={t} value={t}>
              {t.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="filter-status">Filter by status</label>
        <select
          id="filter-status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="field px-3 py-2 text-sm font-medium"
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <span className="text-sm font-medium text-[#667085]">{items.length} findings</span>
      </div>

      {error && <ErrorBanner message={error} />}

      {!loaded && !error ? (
        <TableSkeleton rows={8} cols={8} />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#eef0f3] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                  <th className="px-5 py-2.5">Code</th>
                  <th className="px-3 py-2.5">Establishment</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Title</th>
                  <th className="px-3 py-2.5">Severity</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Conf.</th>
                  <th className="px-3 py-2.5">KB</th>
                </tr>
              </thead>
              <tbody>
                {items.map((f) => (
                  <tr key={f.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3.5 font-mono text-xs text-[#98a2b3]">
                      {f.finding_code.slice(0, 24)}…
                    </td>
                    <td className="px-3 py-3.5">
                      <Link
                        href={`/establishments/${f.establishment_id}`}
                        className="font-mono text-xs font-semibold text-[#0b57d0] hover:underline"
                      >
                        {f.establishment_code}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5 text-[#667085]">{f.finding_type.replace(/_/g, " ")}</td>
                    <td className="px-3 py-3.5">
                      <Link href={`/findings/${f.id}`} className="font-medium text-[#101828] hover:text-[#0b57d0]">
                        {f.title}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5"><SeverityChip severity={f.severity} /></td>
                    <td className="px-3 py-3.5"><StatusChip status={f.status} /></td>
                    <td className="px-3 py-3.5 tabular-nums text-[#344054]">{f.confidence.toFixed(2)}</td>
                    <td className="px-3 py-3.5">{f.kb_verified ? "✅" : "—"}</td>
                  </tr>
                ))}
                {items.length === 0 && !error && (
                  <tr>
                    <td colSpan={8} className="p-10 text-center text-sm text-[#98a2b3]">
                      No findings match the current filters.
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
