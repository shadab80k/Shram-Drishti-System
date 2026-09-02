"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type FindingDetail } from "@/lib/api";
import { AiBoundaryNote, ErrorBanner, SeverityChip, StatusChip } from "@/components/ui";
import { EvidenceCard } from "@/components/EvidenceViewer";
import { IconArrowLeft, IconCheck } from "@/components/icons";

const DECISIONS = [
  { value: "under_review", label: "Start review", desc: "Begin examining the evidence for this finding." },
  { value: "verified", label: "Verify (gap confirmed)", desc: "You confirmed a genuine compliance gap." },
  { value: "dismissed", label: "Dismiss (not a gap)", desc: "Not a compliance gap — record why below." },
  { value: "resolved", label: "Resolve (employer fixed it)", desc: "The employer has corrected the issue." },
];

function StepHeader({ n, title, sub }: { n: number; title: string; sub?: string }) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#eaf1fd] text-[13px] font-bold text-[#0b57d0]">
        {n}
      </span>
      <div>
        <h2 className="text-[15px] font-semibold leading-7 text-[#101828]">{title}</h2>
        {sub ? <p className="mt-0.5 text-xs leading-relaxed text-[#98a2b3]">{sub}</p> : null}
      </div>
    </div>
  );
}

function Spec({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-[10px] font-semibold uppercase tracking-wider text-[#98a2b3]">{label}</dt>
      <dd className="mt-0.5 truncate text-[13px] font-semibold text-[#344054]" title={value}>
        {value}
      </dd>
    </div>
  );
}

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
  if (!finding) {
    return (
      <div className="page-in space-y-6" role="status" aria-live="polite">
        <p className="text-sm text-[#98a2b3]">Loading finding…</p>
        <div className="card space-y-3 p-6">
          <div className="skeleton h-8 w-2/3" />
          <div className="skeleton h-3 w-1/3" />
          <div className="skeleton h-20 w-full" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="skeleton h-64 rounded-[14px]" />
          <div className="skeleton h-64 rounded-[14px]" />
        </div>
      </div>
    );
  }

  const req = finding.requirement;

  return (
    <div className="page-in space-y-6">
      <header className="space-y-3">
        <Link href="/findings" className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0b57d0] hover:underline">
          <IconArrowLeft className="h-4 w-4" /> All findings
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[#101828]">
            {finding.title}
          </h1>
          <SeverityChip severity={finding.severity} />
          <StatusChip status={finding.status} />
        </div>
        <dl className="card grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6">
          <Spec label="Finding ID" value={finding.finding_code} />
          <Spec label="Detector" value={finding.detector} />
          <Spec label="Rule" value={`${finding.rule_code} (${finding.rule_version})`} />
          <Spec label="Confidence" value={finding.confidence.toFixed(2)} />
          <Spec label="Risk contribution" value={`+${finding.risk_contribution}`} />
          {finding.establishment ? (
            <Spec
              label="Establishment"
              value={`${finding.establishment.code} — ${finding.establishment.name}`}
            />
          ) : null}
        </dl>
        {finding.establishment && (
          <Link
            href={`/establishments/${finding.establishment.id}`}
            className="inline-block text-sm font-medium text-[#0b57d0] hover:underline"
          >
            View establishment profile →
          </Link>
        )}
      </header>

      <section className="card space-y-3 p-6">
        <StepHeader n={1} title="What was detected" />
        <p className="pl-10 text-sm leading-relaxed text-[#344054]">{finding.description}</p>
        <div className="ml-10 rounded-xl border border-[#e7e9ee] bg-[#f8f9fc] p-4 text-sm leading-relaxed text-[#475467]">
          <strong className="font-semibold text-[#344054]">System interpretation:</strong>{" "}
          {finding.system_interpretation}
        </div>
      </section>

      <section className="card p-6">
        <StepHeader
          n={2}
          title={`Evidence (${finding.evidence.length})`}
          sub="Each card shows the highlighted region on the original document page. The stored SHA-256 proves the original file is immutable."
        />
        <div className="mt-4 grid gap-4 pl-10 lg:grid-cols-2">
          {finding.evidence.map((ev) => (
            <EvidenceCard key={ev.evidence_id} ev={ev} />
          ))}
          {finding.evidence.length === 0 && (
            <p className="text-sm text-[#98a2b3]">No direct evidence links for this finding.</p>
          )}
        </div>
      </section>

      <section className="card p-6">
        <StepHeader n={3} title="Verified requirement (approved KB)" />
        <div className="mt-3 pl-10">
          {req?.requirement_code ? (
            <div className="space-y-2 text-sm">
              <p>
                <span className="font-mono font-semibold text-[#0b57d0]">{req.requirement_code}</span>{" "}
                — <span className="font-medium text-[#101828]">{req.title}</span>
              </p>
              <p className="text-[#667085]">{req.description}</p>
              {req.evidence_expectation && (
                <p className="text-[#667085]">
                  <strong>Evidence expectation:</strong> {req.evidence_expectation}
                </p>
              )}
              <p className="text-[#667085]">
                <strong>Citation:</strong> {req.citation}
              </p>
              {req.disclaimer && (
                <p className="rounded-lg border border-[#eef0f3] bg-[#f8f9fc] p-2.5 text-xs text-[#98a2b3]">
                  {req.disclaimer}
                </p>
              )}
            </div>
          ) : (
            <p className="rounded-xl border border-[#f9e0dd] bg-[#fffbfa] p-4 text-sm text-[#b3261e]">
              No verified source found. — The system never substitutes an unverified legal claim.
            </p>
          )}
        </div>
      </section>

      {finding.recommended_verification && (
        <section className="card p-6">
          <StepHeader n={4} title="Suggested verification" />
          <p className="mt-3 pl-10 text-sm leading-relaxed text-[#344054]">
            {finding.recommended_verification}
          </p>
        </section>
      )}

      <section className="card p-6">
        <StepHeader
          n={5}
          title="Inspector decision"
          sub="Your decision is appended to the tamper-evident audit chain. The AI cannot finalize any legal outcome."
        />
        <div className="mt-4 grid gap-2.5 pl-10 sm:grid-cols-2">
          {DECISIONS.map((d) => (
            <label
              key={d.value}
              className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors ${
                decision === d.value
                  ? "border-[#0b57d0] bg-[#eaf1fd]"
                  : "border-[#e7e9ee] hover:border-[#aab4c5]"
              }`}
            >
              <input
                type="radio"
                name="decision"
                value={d.value}
                checked={decision === d.value}
                onChange={() => setDecision(d.value)}
                className="mt-0.5 h-4 w-4 accent-[#0b57d0]"
              />
              <span>
                <span className="block text-sm font-semibold text-[#101828]">{d.label}</span>
                <span className="mt-0.5 block text-xs leading-relaxed text-[#667085]">{d.desc}</span>
              </span>
            </label>
          ))}
        </div>
        <div className="mt-4 space-y-3 pl-10">
          <label className="sr-only" htmlFor="note">Verification note</label>
          <textarea
            id="note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Verification note — what did you check, what did the employer say…"
            rows={3}
            className="field w-full px-3 py-2 text-sm"
          />
          <button onClick={submit} disabled={saving} className="btn-primary">
            {saving ? "Recording…" : "Record decision"}
          </button>
          {feedback && (
            <p className="flex items-center gap-1.5 text-xs font-semibold text-[#1a7f37]">
              <IconCheck className="h-4 w-4" /> {feedback}
            </p>
          )}
        </div>

        {finding.human_review.length > 0 && (
          <div className="mt-7 pl-10">
            <h3 className="mb-3 text-sm font-semibold text-[#101828]">Review history</h3>
            <ol>
              {finding.human_review.map((r, i) => (
                <li key={i} className="relative border-l-2 border-[#eef0f3] pb-4 pl-5 last:pb-0">
                  <span
                    className="absolute -left-[7px] top-1 h-3 w-3 rounded-full border-2 border-white bg-[#0b57d0]"
                    aria-hidden="true"
                  />
                  <div className="rounded-xl border border-[#eef0f3] bg-[#f8f9fc] p-3.5 text-sm">
                    <span className="font-semibold text-[#0b57d0]">{r.reviewer}</span>{" "}
                    <span className="text-[#667085]">
                      marked <strong className="font-semibold text-[#344054]">{r.decision.replace(/_/g, " ")}</strong>{" "}
                      at {new Date(r.at).toLocaleString()}
                    </span>
                    {r.note && <p className="mt-1.5 text-[#344054]">“{r.note}”</p>}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        )}
      </section>

      <AiBoundaryNote text={finding.ai_boundary} />
    </div>
  );
}
