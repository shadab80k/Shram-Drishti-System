"use client";

import { useEffect, useState } from "react";
import { API_URL, getToken, api } from "@/lib/api";
import { ErrorBanner } from "@/components/ui";

interface DocDetail {
  id: string;
  doc_type: string;
  title: string;
  period: string;
  status: string;
  sha256: string;
  storage_key: string;
  establishment_id: string;
  pages: {
    id: string;
    page_number: number;
    image_url: string;
    ocr_confidence: number;
  }[];
  tables: { name: string; page: number; columns: string[]; row_count: number }[];
  processing_runs: {
    id: string;
    version: string;
    status: string;
    ocr_provider: string;
    classifier: string;
    classifier_confidence: number;
    fields: number;
    evidence: number;
    duration_ms: number;
    at: string;
  }[];
  immutability_note: string;
}

export default function DocumentPage({ params }: { params: { id: string } }) {
  const { id } = params;
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pageIdx, setPageIdx] = useState(0);
  const [imgUrl, setImgUrl] = useState<string | null>(null);

  useEffect(() => {
    api<DocDetail>(`/documents/${id}`).then(setDoc).catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => {
    if (!doc || doc.pages.length === 0) return;
    const page = doc.pages[Math.min(pageIdx, doc.pages.length - 1)];
    let url: string | null = null;
    fetch(`${API_URL}/documents/${doc.id}/pages/${page.page_number}/image`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((blob) => {
        url = URL.createObjectURL(blob);
        setImgUrl(url);
      })
      .catch((e) => setError(String(e)));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [doc, pageIdx]);

  if (error) return <ErrorBanner message={error} />;
  if (!doc) {
    return (
      <div className="page-in space-y-6" role="status" aria-live="polite">
        <p className="text-sm text-[#98a2b3]">Loading document…</p>
        <div className="card space-y-3 p-6">
          <div className="skeleton h-8 w-1/2" />
          <div className="skeleton h-4 w-1/3" />
        </div>
        <div className="skeleton h-48 rounded-[14px]" />
        <div className="skeleton h-[480px] rounded-[14px]" />
      </div>
    );
  }

  return (
    <div className="page-in space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">
          {doc.doc_type.replace(/_/g, " ")}
        </p>
        <h1 className="mt-1 text-[28px] font-bold tracking-tight text-[#101828] sm:text-3xl">
          {doc.title}
        </h1>
        <p className="mt-1 text-sm text-[#667085]">
          Period {doc.period} · status {doc.status}
        </p>
        <p className="mt-1 font-mono text-xs text-[#98a2b3]">
          sha256: {doc.sha256.slice(0, 32)}… · storage: {doc.storage_key}
        </p>
        <p className="mt-1 text-xs text-[#98a2b3]">{doc.immutability_note}</p>
      </header>

      <section className="card p-6">
        <h2 className="text-[15px] font-semibold text-[#101828]">Processing runs (versioned)</h2>
        <div className="mt-3 overflow-x-auto rounded-xl border border-[#eef0f3]">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#eef0f3] bg-[#f8f9fc] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                <th className="p-2.5">Version</th>
                <th className="p-2.5">OCR</th>
                <th className="p-2.5">Classified as</th>
                <th className="p-2.5">Class conf.</th>
                <th className="p-2.5">Fields</th>
                <th className="p-2.5">Evidence</th>
                <th className="p-2.5">Duration</th>
              </tr>
            </thead>
            <tbody>
              {doc.processing_runs.map((r) => (
                <tr key={r.id} className="border-b border-[#f2f4f7] last:border-0">
                  <td className="p-2.5 font-mono text-xs font-semibold text-[#0b57d0]">{r.version}</td>
                  <td className="p-2.5 text-[#667085]">{r.ocr_provider}</td>
                  <td className="p-2.5 text-[#344054]">{r.classifier?.replace(/_/g, " ")}</td>
                  <td className="p-2.5 tabular-nums">{r.classifier_confidence.toFixed(2)}</td>
                  <td className="p-2.5 tabular-nums">{r.fields}</td>
                  <td className="p-2.5 tabular-nums">{r.evidence}</td>
                  <td className="p-2.5 tabular-nums text-[#667085]">{r.duration_ms.toFixed(0)}ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card p-6">
        <h2 className="text-[15px] font-semibold text-[#101828]">Extracted tables</h2>
        <ul className="mt-3 flex flex-wrap gap-2 text-sm">
          {doc.tables.map((t, i) => (
            <li key={i} className="rounded-lg border border-[#eef0f3] bg-[#f8f9fc] px-3 py-1.5">
              <span className="font-medium text-[#101828]">{t.name}</span>{" "}
              <span className="text-xs text-[#98a2b3]">
                p{t.page} · {t.row_count} rows · {t.columns.join("/")}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[15px] font-semibold text-[#101828]">Pages</h2>
          <div className="flex flex-wrap items-center gap-2">
            {doc.pages.map((p, i) => (
              <button
                key={p.id}
                onClick={() => setPageIdx(i)}
                aria-pressed={i === pageIdx}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                  i === pageIdx
                    ? "bg-[#0b57d0] text-white shadow-sm"
                    : "bg-[#f2f4f7] text-[#475467] hover:bg-[#eef0f3]"
                }`}
              >
                p{p.page_number} · {(p.ocr_confidence * 100).toFixed(0)}%
              </button>
            ))}
          </div>
        </div>
        {imgUrl ? (
          <img
            src={imgUrl}
            alt={`Page ${doc.pages[pageIdx]?.page_number}`}
            className="mx-auto max-w-4xl rounded-xl border border-[#eef0f3] shadow-sm"
          />
        ) : (
          <div className="skeleton mx-auto h-[420px] max-w-4xl rounded-xl" aria-hidden="true" />
        )}
      </section>
    </div>
  );
}
