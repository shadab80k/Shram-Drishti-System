"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, type PriorityItem } from "@/lib/api";
import {
  ErrorBanner,
  PriorityChip,
  ScoreBar,
  StatCard,
  StatSkeleton,
} from "@/components/ui";
import { IconChart, IconClock, IconDoc, IconFactory, IconFlag, IconGauge } from "@/components/icons";

interface Metrics {
  counts: {
    establishments: number;
    documents: number;
    findings: number;
    open_findings: number;
    risk_scores: number;
  };
  findings_by_severity: Record<string, number>;
  findings_by_type: Record<string, number>;
}

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#d92d20",
  high: "#ef6820",
  medium: "#f79009",
  low: "#1a7f37",
};

const TOOLTIP = {
  background: "#ffffff",
  border: "1px solid #e7e9ee",
  borderRadius: 12,
  fontSize: 12,
  color: "#101828",
  boxShadow: "0 8px 24px -4px rgba(16,24,40,0.14)",
};

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [priority, setPriority] = useState<PriorityItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Metrics>("/metrics")
      .then(setMetrics)
      .catch((e) => setError(e.message));
    api<{ items: PriorityItem[] }>("/establishments/priority?limit=10")
      .then((r) => setPriority(r.items))
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <ErrorBanner message={error} />;

  if (!metrics) {
    return (
      <div className="page-in space-y-6" role="status" aria-live="polite">
        <p className="text-sm text-[#98a2b3]">Loading system metrics…</p>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <StatSkeleton key={i} />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="skeleton h-[356px] rounded-[14px] lg:col-span-3" />
          <div className="skeleton h-[356px] rounded-[14px] lg:col-span-2" />
        </div>
      </div>
    );
  }

  const typeData = Object.entries(metrics.findings_by_type).map(([name, count]) => ({
    name: name.replace(/_/g, " "),
    count,
  }));
  const severityData = Object.entries(metrics.findings_by_severity).map(([name, value]) => ({
    name,
    value,
  }));
  const openRatio = Math.round(
    (metrics.counts.open_findings / Math.max(1, metrics.counts.findings)) * 100
  );

  return (
    <div className="page-in space-y-6">
      <header className="space-y-1.5">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[#0b57d0]">
          Shram-Drishti AI
        </p>
        <h1 className="text-[28px] font-bold tracking-tight text-[#101828] sm:text-3xl">
          Inspection Command Overview
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-[#667085]">
          Risk score = <strong className="font-semibold text-[#475467]">inspection priority</strong>,
          not legal guilt. Every finding is traceable to document evidence and an approved
          knowledge-base requirement — every decision remains with the human inspector.
        </p>
      </header>

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Establishments" value={metrics.counts.establishments} icon={<IconFactory />} />
        <StatCard label="Documents Processed" value={metrics.counts.documents} icon={<IconDoc />} />
        <StatCard label="Findings (potential gaps)" value={metrics.counts.findings} icon={<IconFlag />} />
        <StatCard
          label="Open (new / under review)"
          value={metrics.counts.open_findings}
          hint={`${openRatio}% of all findings`}
          tone="amber"
          icon={<IconClock />}
        />
        <StatCard label="Risk Scores Computed" value={metrics.counts.risk_scores} icon={<IconGauge />} />
      </section>

      <section className="grid gap-6 lg:grid-cols-5">
        <div className="card p-5 lg:col-span-3">
          <div className="flex items-center gap-2">
            <IconChart className="h-4 w-4 text-[#98a2b3]" />
            <h2 className="text-[15px] font-semibold text-[#101828]">Findings by Type</h2>
          </div>
          <p className="mb-4 mt-1 text-xs text-[#98a2b3]">
            All eight anomaly detectors — deterministic rules + unsupervised pattern model.
          </p>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={typeData} layout="vertical" margin={{ top: 4, right: 24, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f2f4f7" horizontal={false} />
              <XAxis
                type="number"
                stroke="#98a2b3"
                fontSize={11}
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={132}
                stroke="#475467"
                fontSize={12}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "#f8f9fc" }} />
              <Bar dataKey="count" fill="#0b57d0" radius={[0, 6, 6, 0]} barSize={14} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card p-5 lg:col-span-2">
          <div className="flex items-center gap-2">
            <IconGauge className="h-4 w-4 text-[#98a2b3]" />
            <h2 className="text-[15px] font-semibold text-[#101828]">Findings by Severity</h2>
          </div>
          <p className="mb-4 mt-1 text-xs text-[#98a2b3]">
            Severity drives the explainable risk score (risk-v1, versioned).
          </p>
          <ResponsiveContainer width="100%" height={300}>
            <PieChart>
              <Pie
                data={severityData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                innerRadius={62}
                outerRadius={92}
                paddingAngle={2}
                cornerRadius={4}
              >
                {severityData.map((entry) => (
                  <Cell key={entry.name} fill={SEVERITY_COLORS[entry.name] ?? "#98a2b3"} />
                ))}
              </Pie>
              <Legend
                verticalAlign="bottom"
                iconType="circle"
                iconSize={8}
                wrapperStyle={{ fontSize: 12, color: "#475467" }}
              />
              <Tooltip contentStyle={TOOLTIP} />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 pt-5">
          <div>
            <h2 className="text-[15px] font-semibold text-[#101828]">Top Inspection Priorities</h2>
            <p className="mt-0.5 text-xs text-[#98a2b3]">
              Highest-risk establishments first — open one to walk its evidence chain.
            </p>
          </div>
          <Link href="/establishments" className="text-sm font-medium text-[#0b57d0] hover:underline">
            View all establishments →
          </Link>
        </div>
        {priority.length > 0 ? (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-y border-[#eef0f3] text-left text-[11px] font-semibold uppercase tracking-wide text-[#98a2b3]">
                  <th className="px-5 py-2.5">Rank</th>
                  <th className="px-3 py-2.5">Establishment</th>
                  <th className="px-3 py-2.5">Priority</th>
                  <th className="w-48 px-3 py-2.5">Risk Score</th>
                  <th className="px-3 py-2.5">Findings</th>
                  <th className="px-3 py-2.5">Why flagged</th>
                </tr>
              </thead>
              <tbody>
                {priority.map((item, idx) => (
                  <tr key={item.id} className="border-b border-[#f2f4f7] transition-colors last:border-0 hover:bg-[#f8f9fc]">
                    <td className="px-5 py-3">
                      <span
                        className={`flex h-7 w-7 items-center justify-center rounded-lg text-xs font-bold ${
                          idx === 0
                            ? "bg-[#f9e0dd] text-[#b3261e]"
                            : idx < 3
                              ? "bg-[#fdeede] text-[#b25e09]"
                              : "bg-[#eef0f3] text-[#475467]"
                        }`}
                      >
                        {idx + 1}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <Link href={`/establishments/${item.id}`} className="font-mono text-[13px] font-semibold text-[#0b57d0] hover:underline">
                        {item.code}
                      </Link>
                      <span className="ml-2 text-[#344054]">{item.name}</span>
                    </td>
                    <td className="px-3 py-3">
                      <PriorityChip priority={item.priority} />
                    </td>
                    <td className="px-3 py-3">
                      <ScoreBar score={item.score} />
                    </td>
                    <td className="px-3 py-3 tabular-nums text-[#344054]">{item.finding_count}</td>
                    <td className="max-w-xs px-3 py-3 text-xs text-[#667085]">
                      {item.why.split("\n")[0]}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3 px-5 py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[#eaf1fd]">
              <IconGauge className="h-6 w-6 text-[#0b57d0]" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#101828]">No prioritized establishments yet</p>
              <p className="mt-1 text-xs text-[#98a2b3]">
                Analysis has not ranked any establishment — run the pipeline or upload documents.
              </p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
