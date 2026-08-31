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
  if (!doc) return <p className="text-slate-400">Loading document…</p>;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{doc.title}</h1>
        <p className="mt-1 text-sm text-slate-400">
          {doc.doc_type.replace(/_/g, " ")} · period {doc.period} · status {doc.status}
        </p>
        <p className="mt-1 font-mono text-xs text-slate-500">
          sha256: {doc.sha256.slice(0, 32)}… · storage: {doc.storage_key}
        </p>
        <p className="mt-1 text-xs text-slate-500">{doc.immutability_note}</p>
      </header>

      <section className="card p-4">
        <h2 className="font-semibold">Processing runs (versioned)</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="p-2">Version</th>
                <th className="p-2">OCR</th>
                <th className="p-2">Classified as</th>
                <th className="p-2">Class conf.</th>
                <th className="p-2">Fields</th>
                <th className="p-2">Evidence</th>
                <th className="p-2">Duration</th>
              </tr>
            </thead>
            <tbody>
              {doc.processing_runs.map((r) => (
                <tr key={r.id} className="border-b border-slate-800/50">
                  <td className="p-2 font-mono text-xs">{r.version}</td>
                  <td className="p-2 text-slate-400">{r.ocr_provider}</td>
                  <td className="p-2 text-slate-300">{r.classifier?.replace(/_/g, " ")}</td>
                  <td className="p-2 tabular-nums">{r.classifier_confidence.toFixed(2)}</td>
                  <td className="p-2 tabular-nums">{r.fields}</td>
                  <td className="p-2 tabular-nums">{r.evidence}</td>
                  <td className="p-2 tabular-nums text-slate-400">{r.duration_ms.toFixed(0)}ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card p-4">
        <h2 className="font-semibold">Extracted tables</h2>
        <ul className="mt-2 flex flex-wrap gap-2 text-sm">
          {doc.tables.map((t, i) => (
            <li key={i} className="rounded-lg border border-slate-700 bg-slate-900/60 px-3 py-1.5">
              <span className="text-slate-200">{t.name}</span>{" "}
              <span className="text-xs text-slate-500">
                p{t.page} · {t.row_count} rows · {t.columns.join("/")}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Pages</h2>
          <div className="flex items-center gap-3">
            {doc.pages.map((p, i) => (
              <button
                key={p.id}
                onClick={() => setPageIdx(i)}
                className={`rounded px-2 py-1 text-xs ${
                  i === pageIdx
                    ? "bg-sky-600 text-white"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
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
            className="mx-auto max-w-4xl rounded-lg border border-slate-700"
          />
        ) : (
          <p className="text-sm text-slate-500">Loading page image…</p>
        )}
      </section>
    </div>
  );
}
