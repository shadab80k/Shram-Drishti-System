"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorBanner } from "@/components/ui";

interface KBRequirement {
  id: string;
  requirement_code: string;
  title: string;
  description: string;
  applies_to_doc_types: string[];
  expected_fields: string[];
  evidence_expectation: string;
  severity_hint: string;
  approval_status: string;
  source: { code: string; title: string; citation: string };
  rules: {
    rule_code: string;
    rule_type: string;
    description: string;
    config: Record<string, unknown>;
    severity: string;
    version: string;
  }[];
}

interface KBSources {
  items: {
    id: string;
    code: string;
    title: string;
    citation: string;
    disclaimer: string;
    approval_status: string;
    version: string;
  }[];
  count: number;
  disclaimer: string;
}

export default function KnowledgeBasePage() {
  const [sources, setSources] = useState<KBSources | null>(null);
  const [reqs, setReqs] = useState<KBRequirement[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<KBSources>("/knowledge-base/sources").then(setSources).catch((e) => setError(e.message));
    api<{ items: KBRequirement[] }>("/knowledge-base/requirements")
      .then((r) => setReqs(r.items))
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page-in space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">Approved law content</p>
        <h1 className="mt-1 text-[28px] font-bold tracking-tight text-[#101828] sm:text-3xl">Verified Knowledge Base</h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-[#667085]">
          Only approved content can be cited in findings. The system never invents a labour-code
          clause; when no verified source exists it reports “No verified source found.”
        </p>
      </header>

      {sources && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm leading-relaxed text-amber-800">
          {sources.disclaimer}
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      {reqs.length === 0 && !error ? (
        <div className="space-y-4" role="status" aria-live="polite">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="skeleton h-24 rounded-xl" />
            <div className="skeleton h-24 rounded-xl" />
          </div>
          <div className="skeleton h-64 rounded-xl" />
        </div>
      ) : (
      <section className="grid gap-4 md:grid-cols-2">
        {sources?.items.map((s) => (
          <div key={s.id} className="card p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-sm font-medium text-[#0b57d0]">{s.code}</span>
              <span className="chip bg-[#e2f4e9] text-[#1a7f37]">{s.approval_status}</span>
            </div>
            <h2 className="mt-2 font-medium text-[#101828]">{s.title}</h2>
            <p className="mt-1 text-xs text-[#98a2b3]">{s.citation} · v{s.version}</p>
          </div>
        ))}
      </section>
      )}

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-[#101828]">Requirements & rules ({reqs.length})</h2>
        {reqs.map((req) => (
          <details key={req.id} className="card p-4">
            <summary className="cursor-pointer">
              <span className="font-mono text-sm text-[#0b57d0]">{req.requirement_code}</span>{" "}
              <span className="font-medium text-[#101828]">{req.title}</span>
              <span className="ml-2 text-xs text-[#98a2b3]">
                {req.rules.length} rules · severity hint: {req.severity_hint}
              </span>
            </summary>
            <div className="mt-3 space-y-3 text-sm">
              <p className="text-[#344054]">{req.description}</p>
              <p className="text-xs text-[#98a2b3]">
                Applies to: {req.applies_to_doc_types.join(", ")} · expected fields:{" "}
                {req.expected_fields.join(", ")}
              </p>
              <p className="text-xs text-[#98a2b3]">
                <strong>Evidence expectation:</strong> {req.evidence_expectation} · source:{" "}
                {req.source.code} ({req.source.citation})
              </p>
              <div className="overflow-x-auto rounded-lg border border-[#eef0f3]">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[#eef0f3] bg-[#f8f9fc] text-left text-[#98a2b3]">
                      <th className="p-2">Rule</th>
                      <th className="p-2">Type</th>
                      <th className="p-2">Severity</th>
                      <th className="p-2">v</th>
                      <th className="p-2">Description</th>
                    </tr>
                  </thead>
                  <tbody>
                    {req.rules.map((r) => (
                      <tr key={r.rule_code} className="border-b border-[#f2f4f7] last:border-0">
                        <td className="p-2 font-mono text-[#0b57d0]">{r.rule_code}</td>
                        <td className="p-2 text-[#667085]">{r.rule_type}</td>
                        <td className="p-2 text-[#667085]">{r.severity}</td>
                        <td className="p-2 text-[#98a2b3]">{r.version}</td>
                        <td className="p-2 text-[#344054]">{r.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </details>
        ))}
      </section>
    </div>
  );
}
