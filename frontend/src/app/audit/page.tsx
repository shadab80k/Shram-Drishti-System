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
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Audit Trail</h1>
        <p className="text-sm text-slate-400">
          Every sensitive action is appended to a hash-chained, tamper-evident log: each entry’s
          hash covers the previous entry’s hash, so any silent edit breaks the chain and is
          detectable here.
        </p>
      </header>

      {verify && (
        <div
          className={`rounded-lg border p-3 text-sm ${
            verify.intact
              ? "border-emerald-800/60 bg-emerald-950/20 text-emerald-300"
              : "border-red-800/60 bg-red-950/30 text-red-300"
          }`}
        >
          {verify.intact ? "Chain intact" : "CHAIN BROKEN"} — {verify.entries} entries verified.{" "}
          {verify.note}
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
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
              <tr key={e.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                <td className="p-3 text-xs text-slate-400">
                  {new Date(e.at).toLocaleString()}
                </td>
                <td className="p-3">
                  <span className="text-slate-200">{e.actor}</span>{" "}
                  <span className="text-xs text-slate-500">({e.actor_role})</span>
                </td>
                <td className="p-3 font-mono text-xs text-sky-300">{e.action}</td>
                <td className="p-3 text-xs text-slate-400">
                  {e.resource_type}
                  {e.resource_id ? `/${e.resource_id.slice(0, 8)}` : ""}
                </td>
                <td className="p-3 text-xs text-slate-400">{e.status}</td>
                <td className="p-3 font-mono text-xs text-slate-500">
                  {e.prev_hash} → <span className="text-slate-300">{e.hash}</span>
                </td>
              </tr>
            ))}
            {events.length === 0 && (
              <tr>
                <td colSpan={6} className="p-4 text-center text-sm text-slate-500">
                  No audit events recorded yet — record an inspector decision on a finding to see
                  the chain grow.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
