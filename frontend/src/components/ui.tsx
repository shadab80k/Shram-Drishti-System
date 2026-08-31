"use client";

/** Shared small UI pieces: chips, gauges, score bars, stat cards. */

const PRIORITY_COLORS: Record<string, string> = {
  CRITICAL: "border-red-500/40 bg-red-500/10 text-red-300",
  HIGH: "border-orange-500/40 bg-orange-500/10 text-orange-300",
  MEDIUM: "border-yellow-500/40 bg-yellow-500/10 text-yellow-300",
  LOW: "border-green-500/40 bg-green-500/10 text-green-300",
  NOT_SCORED: "border-slate-500/40 bg-slate-500/10 text-slate-300",
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: "border-red-500/40 bg-red-500/10 text-red-300",
  high: "border-orange-500/40 bg-orange-500/10 text-orange-300",
  medium: "border-yellow-500/40 bg-yellow-500/10 text-yellow-300",
  low: "border-green-500/40 bg-green-500/10 text-green-300",
};

export function PriorityChip({ priority }: { priority: string }) {
  return (
    <span className={`chip ${PRIORITY_COLORS[priority] ?? PRIORITY_COLORS.LOW}`}>
      {priority}
    </span>
  );
}

export function SeverityChip({ severity }: { severity: string }) {
  return (
    <span className={`chip ${SEVERITY_COLORS[severity] ?? SEVERITY_COLORS.low}`}>
      {severity.toUpperCase()}
    </span>
  );
}

export function StatusChip({ status }: { status: string }) {
  const map: Record<string, string> = {
    new: "border-blue-500/40 bg-blue-500/10 text-blue-300",
    under_review: "border-violet-500/40 bg-violet-500/10 text-violet-300",
    verified: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    dismissed: "border-slate-500/40 bg-slate-500/10 text-slate-400",
    resolved: "border-teal-500/40 bg-teal-500/10 text-teal-300",
  };
  return (
    <span className={`chip ${map[status] ?? map.new}`}>
      {status.replace("_", " ")}
    </span>
  );
}

export function ScoreGauge({ score, size = 128 }: { score: number; size?: number }) {
  const color =
    score >= 75 ? "#ef4444" : score >= 55 ? "#f97316" : score >= 35 ? "#eab308" : "#22c55e";
  const pct = Math.max(0, Math.min(100, score));
  return (
    <div
      className="relative flex items-center justify-center rounded-full"
      style={{
        width: size,
        height: size,
        background: `conic-gradient(${color} ${pct * 3.6}deg, #1e2a44 0deg)`,
      }}
    >
      <div
        className="flex flex-col items-center justify-center rounded-full bg-[#0d1626]"
        style={{ width: size - 18, height: size - 18 }}
      >
        <span className="text-2xl font-bold" style={{ color }}>
          {Math.round(score)}
        </span>
        <span className="text-[10px] uppercase tracking-wider text-[#8fa3c0]">
          / 100
        </span>
      </div>
    </div>
  );
}

export function ScoreBar({ score }: { score: number }) {
  const color =
    score >= 75 ? "bg-red-500" : score >= 55 ? "bg-orange-500" : score >= 35 ? "bg-yellow-500" : "bg-green-500";
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#1e2a44]">
      <div
        className={`h-full rounded-full ${color}`}
        style={{ width: `${Math.max(2, Math.min(100, score))}%` }}
      />
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "default" | "red" | "amber" | "green" | "blue";
}) {
  const tones: Record<string, string> = {
    default: "text-white",
    red: "text-red-300",
    amber: "text-amber-300",
    green: "text-emerald-300",
    blue: "text-blue-300",
  };
  return (
    <div className="card p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8fa3c0]">
        {label}
      </div>
      <div className={`mt-1 text-2xl font-bold ${tones[tone]}`}>{value}</div>
      {hint ? <div className="mt-1 text-xs text-[#8fa3c0]">{hint}</div> : null}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
      {message}
    </div>
  );
}

export function AiBoundaryNote({ text }: { text?: string }) {
  return (
    <p className="rounded-lg border border-[#1e2a44] bg-[#0d1626] px-3 py-2 text-[11px] leading-relaxed text-[#8fa3c0]">
      <strong className="text-[#c9d6ec]">AI boundary:</strong>{" "}
      {text ??
        "this finding is system-generated decision support. It is a potential compliance gap requiring verification — not a legal conclusion. The final decision rests with the human inspector."}
    </p>
  );
}
