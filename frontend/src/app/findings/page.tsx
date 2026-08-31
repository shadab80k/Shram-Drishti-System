"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type FindingListItem } from "@/lib/api";
import { ErrorBanner, SeverityChip, StatusChip } from "@/components/ui";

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
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    const params = new URLSearchParams({ limit: "1000" });
    if (typeFilter) params.set("finding_type", typeFilter);
    if (statusFilter) params.set("status", statusFilter);
    api<{ items: FindingListItem[] }>(`/findings?${params}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message));
  }, [typeFilter, statusFilter]);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Findings</h1>
        <p className="text-sm text-slate-400">
          Potential compliance gaps and anomalies — every item requires inspector verification
          before any action. Nothing here is a legal conclusion.
        </p>
      </header>

      <div className="flex flex-wrap gap-3">
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All types</option>
          {TYPES.map((t) => (
            <option key={t} value={t}>
              {t.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <span className="self-center text-sm text-slate-500">{items.length} findings</span>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="p-3">Code</th>
              <th className="p-3">Establishment</th>
              <th className="p-3">Type</th>
              <th className="p-3">Title</th>
              <th className="p-3">Severity</th>
              <th className="p-3">Status</th>
              <th className="p-3">Conf.</th>
              <th className="p-3">KB</th>
            </tr>
          </thead>
          <tbody>
            {items.map((f) => (
              <tr key={f.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                <td className="p-3 font-mono text-xs text-slate-400">{f.finding_code.slice(0, 24)}…</td>
                <td className="p-3">
                  <Link
                    href={`/establishments/${f.establishment_id}`}
                    className="text-sky-300 hover:underline"
                  >
                    {f.establishment_code}
                  </Link>
                </td>
                <td className="p-3 text-slate-400">{f.finding_type.replace(/_/g, " ")}</td>
                <td className="p-3">
                  <Link href={`/findings/${f.id}`} className="text-slate-200 hover:text-sky-300">
                    {f.title}
                  </Link>
                </td>
                <td className="p-3"><SeverityChip severity={f.severity} /></td>
                <td className="p-3"><StatusChip status={f.status} /></td>
                <td className="p-3 tabular-nums text-slate-300">{f.confidence.toFixed(2)}</td>
                <td className="p-3">{f.kb_verified ? "✅" : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
