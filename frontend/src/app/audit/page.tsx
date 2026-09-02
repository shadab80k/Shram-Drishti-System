"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorBanner } from "@/components/ui";

interface AuditEvent {
  id: string;
  actor: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  status: string;
  request_id: string;
  metadata: Record<string, unknown>;
  prev_hash: string;
  hash: string;
  at: string;
}

interface ChainVerify {
  entries: number;
  intact: boolean;
  broken_at: string[];
  note: string;
}

export default function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [verify, setVerify] = useState<ChainVerify | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ items: AuditEvent[] }>("/audit?limit=500")
      .then((r) => setEvents(r.items))
      .catch((e) => setError(e.message));
    api<ChainVerify>("/audit/verify").then(setVerify).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page-in space-y-7">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">Governance</p>
        <h1 className="mt-1 text-[22px] font-semibold tracking-tight text-[#101828]">Audit Trail</h1>
        <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-[#667085]">
          Every sensitive action is appended to a hash-chained, tamper-evident log: each entry’s
          hash covers the previous entry’s hash, so any silent edit breaks the chain and is
          detectable here.
        </p>
      </header>

      {verify && (
        <div
          className={`flex items-center gap-3 rounded-lg border p-3 text-sm ${
            verify.intact
              ? "border-[#c9ecd6] bg-[#f2fbf6] text-[#1a7f37]"
              : "border-[#f9e0dd] bg-[#fffbfa] text-[#b3261e]"
          }`}
        >
          <span
            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
              verify.intact ? "bg-[#1a7f37] text-white" : "bg-[#d92d20] text-white"
            }`}
            aria-hidden="true"
          >
            {verify.intact ? "✓" : "!"}
          </span>
          <span>
            {verify.intact ? "Chain intact" : "CHAIN BROKEN"} — {verify.entries} entries verified.{" "}
            {verify.note}
          </span>
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      {events.length === 0 && !error ? (
        <div className="card overflow-hidden" role="status" aria-live="polite">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="border-b border-[#f2f4f7] p-3">
              <div className="flex gap-4">
                <div className="skeleton h-3.5 w-32" />
                <div className="skeleton h-3.5 flex-1" />
                <div className="skeleton h-3.5 w-24" />
                <div className="skeleton h-3.5 w-40" />
              </div>
            </div>
          ))}
        </div>
      ) : (
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#eef0f3] bg-[#f8f9fc] text-left text-xs font-semibold uppercase tracking-wide text-[#98a2b3]">
                <th className="p-3">When</th>
                <th className="p-3">Actor</th>
                <th className="p-3">Action</th>
                <th className="p-3">Resource</th>
                <th className="p-3">Status</th>
                <th className="p-3">prev → hash</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id} className="border-b border-[#f2f4f7] transition-colors hover:bg-[#f8f9fc]">
                  <td className="p-3 text-xs text-[#667085]">
                    {new Date(e.at).toLocaleString()}
                  </td>
                  <td className="p-3">
                    <span className="text-[#101828]">{e.actor}</span>{" "}
                    <span className="text-xs text-[#98a2b3]">({e.actor_role})</span>
                  </td>
                  <td className="p-3 font-mono text-xs text-[#0b57d0]">{e.action}</td>
                  <td className="p-3 text-xs text-[#667085]">
                    {e.resource_type}
                    {e.resource_id ? `/${e.resource_id.slice(0, 8)}` : ""}
                  </td>
                  <td className="p-3 text-xs text-[#667085]">{e.status}</td>
                  <td className="p-3 font-mono text-[11px] text-[#98a2b3]">
                    {e.prev_hash} → <span className="text-[#344054]">{e.hash}</span>
                  </td>
                </tr>
              ))}
              {events.length === 0 && (
                <tr>
                  <td colSpan={6} className="p-6 text-center text-sm text-[#667085]">
                    No audit events recorded yet — record an inspector decision on a finding to see
                    the chain grow.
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
