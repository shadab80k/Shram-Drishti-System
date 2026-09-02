"use client";

/** Shared small UI pieces: tonal pills, meters, stat tiles, skeletons. */

import { IconCheck } from "@/components/icons";

const PRIORITY_TONE: Record<string, string> = {
  CRITICAL: "bg-[#f9e0dd] text-[#b3261e]",
  HIGH: "bg-[#fdeede] text-[#b25e09]",
  MEDIUM: "bg-[#fef4d9] text-[#9a6b00]",
  LOW: "bg-[#e2f4e9] text-[#1a7f37]",
  NOT_SCORED: "bg-[#eef0f3] text-[#667085]",
};

const SEVERITY_TONE: Record<string, string> = {
  critical: "bg-[#f9e0dd] text-[#b3261e]",
  high: "bg-[#fdeede] text-[#b25e09]",
  medium: "bg-[#fef4d9] text-[#9a6b00]",
  low: "bg-[#e2f4e9] text-[#1a7f37]",
};

const STATUS_TONE: Record<string, string> = {
  new: "bg-[#eaf1fd] text-[#0b57d0]",
  under_review: "bg-[#f0e9fd] text-[#6941c6]",
  verified: "bg-[#e2f4e9] text-[#1a7f37]",
  dismissed: "bg-[#eef0f3] text-[#667085]",
  resolved: "bg-[#e1f3f1] text-[#087f7a]",
  processed: "bg-[#e2f4e9] text-[#1a7f37]",
  pending: "bg-[#eaf1fd] text-[#0b57d0]",
};

const TRACK = "#eef0f3";

function scoreColor(score: number) {
  if (score >= 75) return "#d92d20";
  if (score >= 55) return "#ef6820";
  if (score >= 35) return "#dc6803";
  return "#1a7f37";
}

export function PriorityChip({ priority }: { priority: string }) {
  return (
    <span className={`chip ${PRIORITY_TONE[priority] ?? PRIORITY_TONE.LOW}`}>
      {priority}
    </span>
  );
}

export function SeverityChip({ severity }: { severity: string }) {
  return (
    <span className={`chip ${SEVERITY_TONE[severity] ?? SEVERITY_TONE.low}`}>
      {severity.toUpperCase()}
    </span>
  );
}

export function StatusChip({ status }: { status: string }) {
  return (
    <span className={`chip ${STATUS_TONE[status] ?? STATUS_TONE.new}`}>
      {status.replace("_", " ")}
    </span>
  );
}

/** Compact linear risk meter with the numeric score inline. */
export function ScoreBar({ score }: { score: number }) {
  const color = scoreColor(score);
  const pct = Math.max(0, Math.min(100, score));
  return (
    <div className="flex items-center gap-2.5">
      <span
        className="w-9 text-right text-[15px] font-bold tabular-nums"
        style={{ color }}
      >
        {Math.round(score)}
      </span>
      <div className="h-2 flex-1 overflow-hidden rounded-full" style={{ background: TRACK }}>
        <div
          className="h-full rounded-full transition-[width] duration-500"
          style={{ width: `${pct}%`, background: color }}
        />
      </div>
    </div>
  );
}

/** Circular risk gauge for detail headers. */
export function ScoreGauge({ score, size = 128 }: { score: number; size?: number }) {
  const color = scoreColor(score);
  const pct = Math.max(0, Math.min(100, score));
  return (
    <div
      className="relative flex shrink-0 items-center justify-center rounded-full"
      style={{
        width: size,
        height: size,
        background: `conic-gradient(${color} ${pct * 3.6}deg, ${TRACK} 0deg)`,
      }}
      role="img"
      aria-label={`Risk score ${Math.round(score)} of 100`}
    >
      <div
        className="flex flex-col items-center justify-center rounded-full bg-white"
        style={{ width: size - 16, height: size - 16 }}
      >
        <span className="text-2xl font-bold tabular-nums" style={{ color }}>
          {Math.round(score)}
        </span>
        <span className="text-[10px] font-medium uppercase tracking-wider text-[#98a2b3]">
          / 100
        </span>
      </div>
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "default",
  icon,
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "default" | "red" | "amber" | "green" | "blue";
  icon?: React.ReactNode;
}) {
  const tones: Record<string, string> = {
    default: "text-[#101828]",
    red: "text-[#b3261e]",
    amber: "text-[#b25e09]",
    green: "text-[#1a7f37]",
    blue: "text-[#0b57d0]",
  };
  const iconTone: Record<string, string> = {
    default: "bg-[#eef0f3] text-[#667085]",
    red: "bg-[#f9e0dd] text-[#b3261e]",
    amber: "bg-[#fdeede] text-[#b25e09]",
    green: "bg-[#e2f4e9] text-[#1a7f37]",
    blue: "bg-[#eaf1fd] text-[#0b57d0]",
  };
  return (
    <div className="card p-4">
      <div className="flex items-center gap-2">
        {icon ? <span className={`flex h-5 w-5 items-center justify-center rounded-md ${iconTone[tone]}`}>{icon}</span> : null}
        <span className="text-[10.5px] font-semibold uppercase tracking-[0.06em] text-[#98a2b3]">
          {label}
        </span>
      </div>
      {/* the number is the hero of the tile */}
      <div className={`mt-2 text-[28px] font-bold leading-none tracking-tight tabular-nums ${tones[tone]}`}>
        {value}
      </div>
      {hint ? <div className="mt-2 text-[11.5px] text-[#667085]">{hint}</div> : null}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-[#f9e0dd] bg-[#fffbfa] px-4 py-3 text-sm text-[#b3261e]">
      {message}
    </div>
  );
}

/** Soft banner used for AI-boundary / trust messages. */
export function TrustNote({ icon, children }: { icon?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-[#e7e9ee] bg-[#f8f9fc] px-4 py-3">
      {icon ? <span className="mt-0.5 shrink-0 text-[#667085]">{icon}</span> : null}
      <div className="text-xs leading-relaxed text-[#667085]">{children}</div>
    </div>
  );
}

export function AiBoundaryNote({ text }: { text?: string }) {
  return (
    <TrustNote icon={<IconShieldDot />}>
      <strong className="font-semibold text-[#475467]">AI boundary:</strong>{" "}
      {text ??
        "this finding is system-generated decision support. It is a potential compliance gap requiring verification — not a legal conclusion. The final decision rests with the human inspector."}
    </TrustNote>
  );
}

function IconShieldDot() {
  return <IconCheck className="h-4 w-4" />;
}

/* ---- skeletons ---- */

export function StatSkeleton() {
  return (
    <div className="card flex items-center gap-3.5 p-4" aria-hidden="true">
      <div className="skeleton h-11 w-11 shrink-0 rounded-xl" />
      <div className="w-full space-y-2">
        <div className="skeleton h-2.5 w-20" />
        <div className="skeleton h-7 w-14" />
      </div>
    </div>
  );
}

export function TableSkeleton({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="card overflow-hidden" aria-hidden="true">
      <div className="border-b border-[#eef0f3] bg-[#f8f9fc] p-3">
        <div className="flex gap-4">
          {Array.from({ length: cols }).map((_, i) => (
            <div key={i} className="skeleton h-3 flex-1" />
          ))}
        </div>
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="border-b border-[#f2f4f7] p-3.5 last:border-0">
          <div className="flex items-center gap-4">
            {Array.from({ length: cols }).map((_, i) => (
              <div
                key={i}
                className="skeleton h-3.5 flex-1"
                style={{ maxWidth: `${36 + ((r + i) % 3) * 22}%` }}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function PanelSkeleton({ height = 280 }: { height?: number }) {
  return (
    <div className="card p-5" aria-hidden="true">
      <div className="skeleton h-4 w-40" />
      <div className="skeleton mt-2 h-2.5 w-56" />
      <div className="skeleton mt-4 w-full" style={{ height }} />
    </div>
  );
}
