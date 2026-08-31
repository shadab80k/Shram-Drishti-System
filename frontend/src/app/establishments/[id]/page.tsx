"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type RiskPayload } from "@/lib/api";
import { CopilotChat } from "@/components/CopilotChat";
import { ErrorBanner, PriorityChip, ScoreGauge, SeverityChip, StatusChip } from "@/components/ui";

interface EstDetail {
  id: string;
  code: string;
  name: string;
  sector: string;
  district: string;
  state: string;
  registration_number: string;
  employee_count_declared: number;
  risk: RiskPayload | null;
  documents: {
    id: string;
    doc_type: string;
    title: string;
    period: string;
    status: string;
    sha256: string;
  }[];
  findings: {
    id: string;
    finding_code: string;
    finding_type: string;
    title: string;
    severity: string;
    status: string;
    confidence: number;
    kb_verified: boolean;
  }[];
  disclaimer: string;
}

interface CrossDocView {
  periods: Record<string, { metric: string; value: number; row_count: number; source_documents: number }[]>;
}

export default function EstablishmentDetail({ params }: { params: { id: string } }) {
  const { id } = params;
  const [est, setEst] = useState<EstDetail | null>(null);
  const [crossdoc, setCrossdoc] = useState<CrossDocView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"findings" | "documents" | "crossdoc">("findings");

  useEffect(() => {
    api<EstDetail>(`/establishments/${id}`).then(setEst).catch((e) => setError(e.message));
    api<CrossDocView>(`/establishments/${id}/cross-doc`).then(setCrossdoc).catch(() => null);
  }, [id]);

  if (error) return <ErrorBanner message={error} />;
  if (!est) return <p className="text-slate-400">Loading establishment…</p>;

  const risk = est.risk;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/establishments" className="text-xs text-slate-400 hover:text-sky-300">
            ← All establishments
          </Link>
          <h1 className="mt-1 text-2xl font-bold">{est.name}</h1>
          <p className="text-sm text-slate-400">
            {est.code} · {est.sector} · {est.district}, {est.state} · Reg: {est.registration_number}
          </p>
        </div>
        {risk && (
          <div className="flex items-center gap-4">
            <ScoreGauge score={risk.score} />
            <div>
              <PriorityChip priority={risk.priority} />
              <p className="mt-2 max-w-xs text-xs text-slate-500">
                {risk.model_name} · {risk.score_version} — inspection priority, not legal guilt.
              </p>
            </div>
          </div>
        )}
      </header>

      {risk && (
        <section className="card p-4">
          <h2 className="font-semibold">Why flagged — risk factor decomposition</h2>
          <p className="mt-1 text-xs text-slate-500">{risk.explanation.split("\n")[0]}</p>
          <div className="mt-4 space-y-3">
            {risk.factors.map((f) => (
              <div key={f.factor_key} className="flex flex-wrap items-center gap-3">
                <div className="w-64 shrink-0 text-sm">{f.label}</div>
                <div className="h-4 flex-1 overflow-hidden rounded bg-slate-800">
                  <div
                    className="h-full rounded bg-gradient-to-r from-sky-500 to-indigo-400"
                    style={{ width: `${Math.min(100, (f.points / 75) * 100)}%` }}
                  />
                </div>
                <div className="w-16 text-right text-sm tabular-nums text-sky-300">+{f.points}</div>
              </div>
            ))}
          </div>
          {risk.recommended_next_step && (
            <p className="mt-4 rounded-lg border border-sky-800/50 bg-sky-950/30 p-3 text-sm text-sky-200">
              <strong>Suggested next step:</strong> {risk.recommended_next_step}
            </p>
          )}
        </section>
      )}

      <nav className="flex gap-1 border-b border-slate-800">
        {(
          [
            ["findings", `Findings (${est.findings.length})`],
            ["documents", `Documents (${est.documents.length})`],
            ["crossdoc", "Cross-doc facts"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`px-4 py-2 text-sm ${
              tab === key
                ? "border-b-2 border-sky-400 text-sky-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "findings" && (
        <div className="card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="p-3">Code</th>
                <th className="p-3">Type</th>
                <th className="p-3">Title</th>
                <th className="p-3">Severity</th>
                <th className="p-3">Status</th>
                <th className="p-3">Conf.</th>
                <th className="p-3">KB</th>
              </tr>
            </thead>
            <tbody>
              {est.findings.map((f) => (
                <tr key={f.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                  <td className="p-3">
                    <Link href={`/findings/${f.id}`} className="font-mono text-xs text-sky-300 hover:underline">
                      {f.finding_code}
                    </Link>
                  </td>
                  <td className="p-3 text-slate-400">{f.finding_type.replace(/_/g, " ")}</td>
                  <td className="p-3 text-slate-200">{f.title}</td>
                  <td className="p-3"><SeverityChip severity={f.severity} /></td>
                  <td className="p-3"><StatusChip status={f.status} /></td>
                  <td className="p-3 tabular-nums text-slate-300">{f.confidence.toFixed(2)}</td>
                  <td className="p-3">{f.kb_verified ? "✅" : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "documents" && (
        <div className="card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="p-3">Title</th>
                <th className="p-3">Type</th>
                <th className="p-3">Period</th>
                <th className="p-3">Status</th>
                <th className="p-3">SHA-256 (first 16)</th>
              </tr>
            </thead>
            <tbody>
              {est.documents.map((d) => (
                <tr key={d.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                  <td className="p-3">
                    <Link href={`/documents/${d.id}`} className="text-sky-300 hover:underline">
                      {d.title}
                    </Link>
                  </td>
                  <td className="p-3 text-slate-400">{d.doc_type.replace(/_/g, " ")}</td>
                  <td className="p-3 font-mono text-xs text-slate-400">{d.period}</td>
                  <td className="p-3 text-slate-300">{d.status}</td>
                  <td className="p-3 font-mono text-xs text-slate-500">{d.sha256}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "crossdoc" && crossdoc && (
        <div className="card p-4">
          <h2 className="font-semibold">Normalized cross-document facts</h2>
          <p className="mt-1 text-xs text-slate-500">
            Wage, attendance and EPF records merged into one establishment-level fact view — the
            input to cross-document consistency checks.
          </p>
          {Object.entries(crossdoc.periods).map(([period, facts]) => (
            <details key={period} className="mt-3 rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <summary className="cursor-pointer text-sm font-medium text-slate-200">
                {period} — {facts.length} normalized facts
              </summary>
              <div className="mt-2 max-h-60 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-500">
                      <th className="p-1.5">Metric</th>
                      <th className="p-1.5">Value</th>
                      <th className="p-1.5">Rows</th>
                      <th className="p-1.5">Source docs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {facts.map((f, i) => (
                      <tr key={i} className="border-t border-slate-800/50">
                        <td className="p-1.5 font-mono">{f.metric}</td>
                        <td className="p-1.5 tabular-nums">{f.value}</td>
                        <td className="p-1.5 tabular-nums">{f.row_count}</td>
                        <td className="p-1.5 tabular-nums">{f.source_documents}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          ))}
        </div>
      )}

      <CopilotChat establishmentId={est.id} establishmentName={est.name} />

      <p className="text-xs text-slate-500">{est.disclaimer}</p>
    </div>
  );
}
