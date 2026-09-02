"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, PRIORITY_LIMIT_MAX, type PriorityItem } from "@/lib/api";
import { ErrorBanner, PriorityChip, ScoreBar, TableSkeleton } from "@/components/ui";
import { IconFactory, IconSearch } from "@/components/icons";

export default function EstablishmentsPage() {
  const [items, setItems] = useState<PriorityItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    // backend accepts limit ≤ 100 here (le=100); 500 was rejected with 422
    api<{ items: PriorityItem[] }>(`/establishments/priority?limit=${PRIORITY_LIMIT_MAX}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <ErrorBanner message={error} />;

  const all = items ?? [];
  const loading = items === null;
  const filtered = loading
    ? []
    : all.filter(
        (i) =>
          i.name.toLowerCase().includes(query.toLowerCase()) ||
          i.code.toLowerCase().includes(query.toLowerCase())
      );

  return (
    <div className="page-in space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">Workload</p>
          <h1 className="text-[22px] font-semibold tracking-tight text-[#101828]">
            Establishments
          </h1>
          <p className="mt-1 text-[13px] text-[#667085]">
            {loading
              ? "Loading ranked establishments…"
              : `Ranked by explainable inspection priority (${all.length} establishments analysed).`}
          </p>
        </div>
        <label className="relative block">
          <span className="sr-only">Search by establishment name or code</span>
          <IconSearch className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#98a2b3]" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search name / code…"
            className="field w-72 pl-10"
          />
        </label>
      </header>

      {loading ? (
        <TableSkeleton rows={9} cols={5} />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#eef0f3] text-left text-[10px] font-semibold uppercase tracking-[0.08em] text-[#98a2b3]">
                  <th className="px-5 py-2.5">Establishment</th>
                  <th className="px-3 py-2.5">Code</th>
                  <th className="px-3 py-2.5">Priority</th>
                  <th className="w-52 px-3 py-2.5">Risk Score</th>
                  <th className="px-3 py-2.5">Open Findings</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#eef0f3] text-[#667085]">
                          <IconFactory className="h-4 w-4" />
                        </span>
                        <Link href={`/establishments/${item.id}`} className="font-semibold text-[#101828] hover:text-[#0b57d0]">
                          {item.name}
                        </Link>
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <Link href={`/establishments/${item.id}`} className="font-mono text-[11.5px] font-medium text-[#0b57d0] hover:underline">
                        {item.code}
                      </Link>
                    </td>
                    <td className="px-3 py-3">
                      <PriorityChip priority={item.priority} />
                    </td>
                    <td className="px-3 py-3">
                      <ScoreBar score={item.score} />
                    </td>
                    <td className="px-3 py-3 tabular-nums text-[#344054]">{item.finding_count}</td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={5} className="p-10 text-center text-sm text-[#98a2b3]">
                      <span className="mb-2 block text-2xl">🔍</span>
                      No establishments match the search.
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
