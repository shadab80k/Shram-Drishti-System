"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type FindingDetail } from "@/lib/api";
import { AiBoundaryNote, ErrorBanner, SeverityChip, StatusChip } from "@/components/ui";
import { EvidenceCard } from "@/components/EvidenceViewer";

const DECISIONS = [
  { value: "under_review", label: "Start review" },
  { value: "verified", label: "Verify (gap confirmed)" },
  { value: "dismissed", label: "Dismiss (not a gap)" },
  { value: "resolved", label: "Resolve (employer fixed it)" },
];

export default function FindingDetailPage({ params }: { params: { id: string } }) {
  const { id } = params;
  const [finding, setFinding] = useState<FindingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [decision, setDecision] = useState("under_review");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState("");

  const load = () => {
    api<FindingDetail>(`/findings/${id}`)
      .then(setFinding)
      .catch((e) => setError(e.message));
  };
  useEffect(load, [id]);

  const submit = async () => {
    setSaving(true);
    setFeedback("");
    try {
      await api(`/findings/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: decision, note }),
      });
      setNote("");
      setFeedback("Decision recorded. Audit entry appended to the hash chain.");
      load();
    } catch (e) {
      setFeedback(`Failed: ${(e as Error).message}`);
    } finally {
      setSaving(false);
    }
  };

  if (error) return <ErrorBanner message={error} />;
  if (!finding) return <p className="text-slate-400">Loading finding…</p>;

  const req = finding.requirement;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <Link href="/findings" className="text-xs text-slate-400 hover:text-sky-300">
          ← All findings
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold">{finding.title}</h1>
          <SeverityChip severity={finding.severity} />
          <StatusChip status={finding.status} />
        </div>
        <p className="font-mono text-xs text-slate-500">
          {finding.finding_code} · detector: {finding.detector} · rule: {finding.rule_code} (
          {finding.rule_version}) · confidence {finding.confidence.toFixed(2)} · risk contribution +
          {finding.risk_contribution}
        </p>
        {finding.establishment && (
          <p className="text-sm text-slate-400">
            Establishment:{" "}
            <Link
              href={`/establishments/${finding.establishment.id}`}
              className="text-sky-300 hover:underline"
            >
              {finding.establishment.code} — {finding.establishment.name}
            </Link>
          </p>
        )}
      </header>

      <section className="card space-y-3 p-4">
        <h2 className="font-semibold">What was detected</h2>
        <p className="text-sm text-slate-300">{finding.description}</p>
        <div className="rounded-lg border border-amber-800/50 bg-amber-950/20 p-3 text-sm text-amber-200">
          <strong>System interpretation:</strong> {finding.system_interpretation}
        </div>
      </section>

      <section className="card p-4">
        <h2 className="font-semibold">Evidence ({finding.evidence.length})</h2>
        <p className="mt-1 text-xs text-slate-500">
          Click an evidence card to see the highlighted region on the original document page. The
          stored SHA-256 proves the original file is immutable.
        </p>
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {finding.evidence.map((ev) => (
            <EvidenceCard key={ev.evidence_id} ev={ev} />
          ))}
          {finding.evidence.length === 0 && (
            <p className="text-sm text-slate-500">No direct evidence links for this finding.</p>
          )}
        </div>
      </section>

      <section className="card p-4">
        <h2 className="font-semibold">Verified requirement (approved KB)</h2>
        {req?.requirement_code ? (
          <div className="mt-2 space-y-2 text-sm">
            <p>
              <span className="font-mono text-sky-300">{req.requirement_code}</span> —{" "}
              <span className="font-medium text-slate-200">{req.title}</span>
            </p>
            <p className="text-slate-400">{req.description}</p>
            {req.evidence_expectation && (
              <p className="text-slate-400">
                <strong>Evidence expectation:</strong> {req.evidence_expectation}
              </p>
            )}
            <p className="text-slate-400">
              <strong>Citation:</strong> {req.citation}
            </p>
            {req.disclaimer && (
              <p className="rounded border border-slate-700 bg-slate-900/60 p-2 text-xs text-slate-500">
                {req.disclaimer}
              </p>
            )}
          </div>
        ) : (
          <p className="mt-2 rounded-lg border border-red-900/50 bg-red-950/20 p-3 text-sm text-red-300">
            No verified source found. — The system never substitutes an unverified legal claim.
          </p>
        )}
      </section>

      {finding.recommended_verification && (
        <section className="card p-4">
          <h2 className="font-semibold">Suggested verification</h2>
          <p className="mt-2 text-sm text-slate-300">{finding.recommended_verification}</p>
        </section>
      )}

      <section className="card p-4">
        <h2 className="font-semibold">Inspector decision</h2>
        <p className="mt-1 text-xs text-slate-500">
          Your decision is appended to the tamper-evident audit chain. The AI cannot finalize any
          legal outcome.
        </p>
        <div className="mt-3 space-y-3">
          <select
            value={decision}
            onChange={(e) => setDecision(e.target.value)}
            className="w-72 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
          >
            {DECISIONS.map((d) => (
              <option key={d.value} value={d.value}>
                {d.label}
              </option>
            ))}
          </select>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Verification note — what did you check, what did the employer say…"
            rows={3}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
          />
          <button
            onClick={submit}
            disabled={saving}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium hover:bg-sky-500 disabled:opacity-50"
          >
            {saving ? "Recording…" : "Record decision"}
          </button>
          {feedback && <p className="text-xs text-emerald-400">{feedback}</p>}
        </div>

        {finding.human_review.length > 0 && (
          <div className="mt-6">
            <h3 className="text-sm font-semibold text-slate-200">Review history</h3>
            <ul className="mt-2 space-y-2">
              {finding.human_review.map((r, i) => (
                <li key={i} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-sm">
                  <span className="font-medium text-sky-300">{r.reviewer}</span>{" "}
                  <span className="text-slate-400">
                    marked <strong>{r.decision.replace(/_/g, " ")}</strong> at{" "}
                    {new Date(r.at).toLocaleString()}
                  </span>
                  {r.note && <p className="mt-1 text-slate-300">“{r.note}”</p>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <AiBoundaryNote text={finding.ai_boundary} />
    </div>
  );
}
