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
import { ErrorBanner, PriorityChip, ScoreBar, StatCard } from "@/components/ui";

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

const TYPE_COLORS = [
  "#38bdf8",
  "#818cf8",
  "#f472b6",
  "#facc15",
  "#4ade80",
  "#fb923c",
  "#a78bfa",
  "#2dd4bf",
];

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#f87171",
  high: "#fb923c",
  medium: "#facc15",
  low: "#4ade80",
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
  if (!metrics) return <p className="text-slate-400">Loading system metrics…</p>;

  const typeData = Object.entries(metrics.findings_by_type).map(([name, count]) => ({
    name: name.replace(/_/g, " "),
    count,
  }));
  const severityData = Object.entries(metrics.findings_by_severity).map(([name, value]) => ({
    name,
    value,
  }));

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <p className="text-sm font-medium tracking-wide text-sky-300">
          Shram-Drishti AI — Explainable Inspection Intelligence
        </p>
        <h1 className="text-2xl font-bold">Inspection Command Overview</h1>
        <p className="max-w-3xl text-sm text-slate-400">
          Risk score = <strong>inspection priority</strong>, not legal guilt. Every finding below
          is traceable to document evidence and an approved knowledge-base requirement, and every
          decision remains with the human inspector.
        </p>
      </header>

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Establishments" value={metrics.counts.establishments} />
        <StatCard label="Documents Processed" value={metrics.counts.documents} />
        <StatCard label="Findings (potential gaps)" value={metrics.counts.findings} />
        <StatCard label="Open (new / under review)" value={metrics.counts.open_findings} />
        <StatCard label="Risk Scores Computed" value={metrics.counts.risk_scores} />
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="card p-4">
          <h2 className="mb-1 font-semibold">Findings by Type</h2>
          <p className="mb-3 text-xs text-slate-500">
            All eight anomaly detectors from the architecture: deterministic rules + unsupervised
            pattern model.
          </p>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={typeData} margin={{ top: 5, right: 10, left: -18, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="name" stroke="#64748b" fontSize={10} interval={0} angle={-20} dy={10} />
              <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #1e293b", fontSize: 12 }}
              />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {typeData.map((_, i) => (
                  <Cell key={i} fill={TYPE_COLORS[i % TYPE_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card p-4">
          <h2 className="mb-1 font-semibold">Findings by Severity</h2>
          <p className="mb-3 text-xs text-slate-500">
            Severity drives the explainable weighted-factor risk score (risk-v1, versioned).
          </p>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie
                data={severityData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                innerRadius={60}
                outerRadius={95}
                paddingAngle={3}
              >
                {severityData.map((entry) => (
                  <Cell
                    key={entry.name}
                    fill={SEVERITY_COLORS[entry.name] ?? "#64748b"}
                  />
                ))}
              </Pie>
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #1e293b", fontSize: 12 }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card p-4">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="font-semibold">Top Inspection Priorities</h2>
          <Link href="/establishments" className="text-sm text-sky-400 hover:underline">
            View all establishments →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="p-2">Establishment</th>
                <th className="p-2">Priority</th>
                <th className="p-2">Score</th>
                <th className="p-2">Findings</th>
                <th className="p-2">Why flagged</th>
              </tr>
            </thead>
            <tbody>
              {priority.map((item) => (
                <tr key={item.id} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                  <td className="p-2">
                    <Link href={`/establishments/${item.id}`} className="font-medium text-sky-300 hover:underline">
                      {item.code}
                    </Link>
                    <span className="ml-2 text-slate-400">{item.name}</span>
                  </td>
                  <td className="p-2">
                    <PriorityChip priority={item.priority} />
                  </td>
                  <td className="w-40 p-2">
                    <ScoreBar score={item.score} />
                  </td>
                  <td className="p-2 tabular-nums text-slate-300">{item.finding_count}</td>
                  <td className="max-w-md p-2 text-xs text-slate-400">
                    {item.why.split("\n")[0]}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
