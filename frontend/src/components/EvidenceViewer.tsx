"use client";

import { useEffect, useRef, useState } from "react";
import { API_URL, getToken, type EvidenceItem } from "@/lib/api";

/**
 * Document page image with evidence bbox overlay.
 * bbox = [x0, y0, x1, y1] in the 1240x900 page space of the generated pages.
 */
export function EvidenceImage({ ev }: { ev: EvidenceItem }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  // page images are served with auth; fetch -> object URL
  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(
          `${API_URL}/documents/${ev.document_id}/pages/${ev.page_number}/image`,
          { headers: { Authorization: `Bearer ${getToken()}` } }
        );
        if (!res.ok) throw new Error(`image fetch ${res.status}`);
        const blob = await res.blob();
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        if (imgRef.current) imgRef.current.src = url;
        setLoading(false);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "failed to load page image");
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [ev.document_id, ev.page_number]);

  // bbox is in the fixed 1240x900 page space; render as % of the image
  const PAGE_W = 1240;
  const PAGE_H = 900;
  const bbox = ev.bbox;

  return (
    <div className="relative w-full overflow-hidden rounded-lg border border-[#e7e9ee] bg-[#f8f9fc]">
      {loading ? (
        <div className="flex h-64 items-center justify-center text-xs text-[#98a2b3]">
          loading page image…
        </div>
      ) : error ? (
        <div className="flex h-64 items-center justify-center text-xs text-red-700">
          {error}
        </div>
      ) : (
        <div className="relative inline-block">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            ref={(el) => {
              imgRef.current = el;
            }}
            alt={`page ${ev.page_number}`}
            className="block max-w-full"
            style={{ width: "100%" }}
            onLoad={() => undefined}
          />
          {bbox ? (
            <div
              className="absolute rounded border-2 border-red-600 bg-red-500/15 shadow-[0_0_0_2px_rgba(255,255,255,0.6)]"
              style={{
                left: `${bbox[0] * (100 / PAGE_W)}%`,
                top: `${bbox[1] * (100 / PAGE_H)}%`,
                width: `${(bbox[2] - bbox[0]) * (100 / PAGE_W)}%`,
                height: `${(bbox[3] - bbox[1]) * (100 / PAGE_H)}%`,
              }}
            />
          ) : null}
          <div className="absolute bottom-1 right-1 rounded bg-[#202124]/75 px-2 py-0.5 text-[10px] font-medium text-white">
            page {ev.page_number} · doc {ev.document_id.slice(0, 8)}
            {bbox ? " · highlighted region" : ""}
          </div>
        </div>
      )}
    </div>
  );
}

export function EvidenceCard({ ev }: { ev: EvidenceItem }) {
  return (
    <div className="card p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-[#667085]">
        <span className="chip bg-[#eaf1fd] text-[#0b57d0]">
          {ev.doc_type.replace("_", " ")}
        </span>
        <span>page {ev.page_number}</span>
        <span>·</span>
        <span>conf {ev.confidence.toFixed(2)}</span>
        <span className="ml-auto font-mono text-[10px] text-[#98a2b3]">
          sha256 {ev.document_sha256.slice(0, 10)}…
        </span>
      </div>
      <EvidenceImage ev={ev} />
      {ev.reason ? (
        <div className="mt-2 text-[11px] text-[#667085]">
          <span className="font-semibold text-[#344054]">Why linked: </span>
          {ev.reason}
        </div>
      ) : null}
    </div>
  );
}
