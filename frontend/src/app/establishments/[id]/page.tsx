"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type RiskPayload } from "@/lib/api";
import { CopilotChat } from "@/components/CopilotChat";
import {
  ErrorBanner,
  PriorityChip,
  ScoreGauge,
  SeverityChip,
  StatusChip,
  TrustNote,
} from "@/components/ui";
import { IconArrowLeft } from "@/components/icons";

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
  if (!est) {
    return (
      <div className="page-in space-y-6" role="status" aria-live="polite">
        <p className="text-sm text-[#98a2b3]">Loading establishment…</p>
        <div className="card flex items-center justify-between gap-6 p-6">
          <div className="w-full max-w-xl space-y-3">
            <div className="skeleton h-3 w-28" />
            <div className="skeleton h-9 w-2/3" />
            <div className="skeleton h-4 w-1/2" />
          </div>
          <div className="skeleton h-32 w-32 rounded-full" />
        </div>
        <div className="skeleton h-64 rounded-[14px]" />
      </div>
    );
  }

  const risk = est.risk;
  const openFindings = est.findings.filter((f) => f.status === "new" || f.status === "under_review").length;

  return (
    <div className="page-in space-y-6">
      <Link href="/establishments" className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0b57d0] hover:underline">
        <IconArrowLeft className="h-4 w-4" /> All establishments
      </Link>

      <header className="card flex flex-wrap items-start justify-between gap-6 p-6">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">
            {est.code}
          </p>
          <h1 className="mt-1 text-[28px] font-bold leading-tight tracking-tight text-[#101828]">
            {est.name}
          </h1>
          <p className="mt-2 text-sm text-[#667085]">
            {est.sector} · {est.district}, {est.state} · Reg: {est.registration_number} ·{" "}
            {est.employee_count_declared} declared employees
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <span className="chip bg-[#eef0f3] text-[#475467]">{est.findings.length} findings</span>
            <span className="chip bg-[#eef0f3] text-[#475467]">{est.documents.length} documents</span>
            <span className="chip bg-[#fef4d9] text-[#9a6b00]">{openFindings} open</span>
          </div>
        </div>
        {risk && (
          <div className="flex items-center gap-5">
            <ScoreGauge score={risk.score} />
            <div className="max-w-[220px]">
              <PriorityChip priority={risk.priority} />
              <p className="mt-2 text-xs leading-relaxed text-[#98a2b3]">
                {risk.model_name} · {risk.score_version} — inspection priority, not legal guilt.
              </p>
            </div>
          </div>
        )}
      </header>

      {risk && (
        <section className="card p-6">
          <h2 className="text-[15px] font-semibold text-[#101828]">
            Why flagged — risk factor decomposition
          </h2>
          <p className="mt-1 text-xs text-[#98a2b3]">{risk.explanation.split("\n")[0]}</p>
          <div className="mt-5 space-y-4">
            {risk.factors.map((f) => (
              <div key={f.factor_key} className="flex flex-wrap items-center gap-4">
                <div className="w-60 shrink-0 text-sm font-medium text-[#344054]">{f.label}</div>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#eef0f3]">
                  <div
                    className="h-full rounded-full bg-[#0b57d0] transition-[width] duration-500"
                    style={{ width: `${Math.min(100, (f.points / 75) * 100)}%` }}
                  />
                </div>
                <div className="w-14 text-right text-sm font-bold tabular-nums text-[#0b57d0]">
                  +{f.points}
                </div>
              </div>
            ))}
          </div>
          {risk.recommended_next_step && (
            <div className="mt-5 rounded-xl border border-[#d0e2fc] bg-[#eaf1fd] p-4 text-sm leading-relaxed text-[#0b57d0]">
              <strong className="font-semibold">Suggested next step:</strong>{" "}
              {risk.recommended_next_step}
            </div>
          )}
        </section>
      )}

      <nav className="flex gap-1 border-b border-[#e7e9ee]" aria-label="Establishment sections">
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
            aria-current={tab === key ? "true" : undefined}
            className={`-mb-px border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${
              tab === key
                ? "border-[#0b57d0] text-[#0b57d0]"
                : "border-transparent text-[#667085] hover:text-[#101828]"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "findings" && (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#eef0f3] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                  <th className="px-5 py-2.5">Code</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Title</th>
                  <th className="px-3 py-2.5">Severity</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Conf.</th>
                  <th className="px-3 py-2.5">KB</th>
                </tr>
              </thead>
              <tbody>
                {est.findings.map((f) => (
                  <tr key={f.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3.5">
                      <Link href={`/findings/${f.id}`} className="font-mono text-xs font-semibold text-[#0b57d0] hover:underline">
                        {f.finding_code}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5 text-[#667085]">{f.finding_type.replace(/_/g, " ")}</td>
                    <td className="px-3 py-3.5 font-medium text-[#101828]">{f.title}</td>
                    <td className="px-3 py-3.5"><SeverityChip severity={f.severity} /></td>
                    <td className="px-3 py-3.5"><StatusChip status={f.status} /></td>
                    <td className="px-3 py-3.5 tabular-nums text-[#344054]">{f.confidence.toFixed(2)}</td>
                    <td className="px-3 py-3.5">{f.kb_verified ? "✅" : "—"}</td>
                  </tr>
                ))}
                {est.findings.length === 0 && (
                  <tr>
                    <td colSpan={7} className="p-10 text-center text-sm text-[#98a2b3]">
                      No findings for this establishment.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "documents" && (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#eef0f3] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                  <th className="px-5 py-2.5">Title</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Period</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">SHA-256 (first 16)</th>
                </tr>
              </thead>
              <tbody>
                {est.documents.map((d) => (
                  <tr key={d.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3.5">
                      <Link href={`/documents/${d.id}`} className="font-medium text-[#0b57d0] hover:underline">
                        {d.title}
                      </Link>
                    </td>
                    <td className="px-3 py-3.5 text-[#667085]">{d.doc_type.replace(/_/g, " ")}</td>
                    <td className="px-3 py-3.5 font-mono text-xs text-[#667085]">{d.period}</td>
                    <td className="px-3 py-3.5"><StatusChip status={d.status} /></td>
                    <td className="px-3 py-3.5 font-mono text-xs text-[#98a2b3]">{d.sha256}</td>
                  </tr>
                ))}
                {est.documents.length === 0 && (
                  <tr>
                    <td colSpan={5} className="p-10 text-center text-sm text-[#98a2b3]">
                      No documents ingested for this establishment yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "crossdoc" && crossdoc && (
        <div className="card p-6">
          <h2 className="text-[15px] font-semibold text-[#101828]">Normalized cross-document facts</h2>
          <p className="mt-1 text-xs leading-relaxed text-[#98a2b3]">
            Wage, attendance and EPF records merged into one establishment-level fact view — the
            input to cross-document consistency checks.
          </p>
          {Object.entries(crossdoc.periods).map(([period, facts]) => (
            <details key={period} className="mt-3 rounded-xl border border-[#e7e9ee] bg-[#f8f9fc] p-4" open>
              <summary className="cursor-pointer text-sm font-semibold text-[#101828]">
                {period} — {facts.length} normalized facts
              </summary>
              <div className="scrollbar-thin mt-3 max-h-60 overflow-y-auto rounded-lg border border-[#eef0f3] bg-white">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-[#98a2b3]">
                      <th className="p-2">Metric</th>
                      <th className="p-2">Value</th>
                      <th className="p-2">Rows</th>
                      <th className="p-2">Source docs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {facts.map((f, i) => (
                      <tr key={i} className="border-t border-[#f2f4f7]">
                        <td className="p-2 font-mono text-[#344054]">{f.metric}</td>
                        <td className="p-2 tabular-nums font-semibold">{f.value}</td>
                        <td className="p-2 tabular-nums">{f.row_count}</td>
                        <td className="p-2 tabular-nums">{f.source_documents}</td>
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

      <TrustNote>{est.disclaimer}</TrustNote>
    </div>
  );
}
