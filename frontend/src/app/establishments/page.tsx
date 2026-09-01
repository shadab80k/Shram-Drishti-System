"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, PRIORITY_LIMIT_MAX, type PriorityItem } from "@/lib/api";
import { ErrorBanner, PriorityChip, ScoreBar } from "@/components/ui";

export default function EstablishmentsPage() {
  const [items, setItems] = useState<PriorityItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    // backend accepts limit ≤ 100 here (le=100); 500 was rejected with 422
    api<{ items: PriorityItem[] }>(`/establishments/priority?limit=${PRIORITY_LIMIT_MAX}`)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <ErrorBanner message={error} />;

  const filtered = items.filter(
    (i) =>
      i.name.toLowerCase().includes(query.toLowerCase()) ||
      i.code.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Establishments</h1>
          <p className="text-sm text-slate-400">
            Ranked by explainable inspection priority ({items.length} establishments analysed).
          </p>
        </div>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search name / code…"
          className="w-64 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm outline-none placeholder:text-slate-500 focus:border-sky-500"
        />
      </header>

      <div className="card overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="p-3">Code</th>
              <th className="p-3">Name</th>
              <th className="p-3">Priority</th>
              <th className="p-3">Risk Score</th>
              <th className="p-3">Open Findings</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((item) => (
              <tr key={item.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                <td className="p-3">
                  <Link href={`/establishments/${item.id}`} className="font-mono text-sky-300 hover:underline">
                    {item.code}
                  </Link>
                </td>
                <td className="p-3 text-slate-200">{item.name}</td>
                <td className="p-3">
                  <PriorityChip priority={item.priority} />
                </td>
                <td className="w-48 p-3">
                  <ScoreBar score={item.score} />
                </td>
                <td className="p-3 tabular-nums text-slate-300">{item.finding_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
