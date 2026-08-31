"use client";

import { useState } from "react";
import { api } from "@/lib/api";

interface CopilotMessage {
  role: "user" | "copilot";
  text: string;
  grounded?: boolean;
}

export function CopilotChat({
  establishmentId,
  establishmentName,
}: {
  establishmentId?: string;
  establishmentName?: string;
}) {
  const [messages, setMessages] = useState<CopilotMessage[]>([
    {
      role: "copilot",
      text: establishmentName
        ? `Copilot ready for ${establishmentName}. Ask: "why was this flagged?", "show the evidence", "what should I verify next?". I answer only from verified system records.`
        : "Copilot ready. Ask about an establishment or a finding — I answer only from verified system records and approved knowledge-base content.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(question: string) {
    if (!question.trim() || busy) return;
    setMessages((m) => [...m, { role: "user", text: question }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api<{ answer: string; grounded: boolean }>(
        "/copilot/ask",
        {
          method: "POST",
          body: JSON.stringify({
            question,
            establishment_id: establishmentId ?? undefined,
          }),
        }
      );
      setMessages((m) => [
        ...m,
        { role: "copilot", text: res.answer, grounded: res.grounded },
      ]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        {
          role: "copilot",
          text:
            e instanceof Error
              ? `Error: ${e.message}`
              : "Something went wrong.",
          grounded: false,
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  const suggestions = [
    "Why was this establishment flagged?",
    "Show the evidence for these findings",
    "Which records are inconsistent?",
    "What should the inspector verify next?",
    "Summarize this case",
  ];

  return (
    <div className="card flex h-full flex-col">
      <div className="border-b border-[#1e2a44] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#8fa3c0]">
        Inspector Copilot · grounded, deterministic
      </div>
      <div className="scrollbar-thin flex-1 space-y-3 overflow-y-auto px-4 py-3 text-sm" style={{ maxHeight: 420 }}>
        {messages.map((m, i) => (
          <div
            key={i}
            className={
              m.role === "user"
                ? "ml-auto max-w-[85%] rounded-lg bg-[#1e3a5f] px-3 py-2"
                : "max-w-[92%] rounded-lg border border-[#1e2a44] bg-[#0d1626] px-3 py-2"
            }
          >
            {m.role === "copilot" ? (
              <div className="mb-1 flex items-center gap-2 text-[10px] uppercase tracking-wider text-[#8fa3c0]">
                copilot
                {m.grounded === true ? (
                  <span className="chip border-emerald-500/40 bg-emerald-500/10 text-emerald-300">
                    grounded
                  </span>
                ) : m.grounded === false ? (
                  <span className="chip border-amber-500/40 bg-amber-500/10 text-amber-300">
                    ungrounded
                  </span>
                ) : null}
              </div>
            ) : null}
            <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
          </div>
        ))}
        {busy ? (
          <div className="text-xs text-[#8fa3c0]">copilot is checking records…</div>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-1 border-t border-[#1e2a44] px-3 py-2">
        {suggestions.map((s) => (
          <button
            key={s}
            onClick={() => ask(s)}
            className="chip border-[#24314f] bg-[#101a2e] text-[#8fa3c0] transition-colors hover:text-white"
          >
            {s}
          </button>
        ))}
      </div>
      <form
        className="flex gap-2 border-t border-[#1e2a44] p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about this case…"
          className="flex-1 rounded-md border border-[#1e2a44] bg-[#0d1626] px-3 py-2 text-sm outline-none placeholder:text-[#5a6f8f] focus:border-[#3b82f6]"
        />
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-[#1d4ed8] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#2563eb] disabled:opacity-50"
        >
          Ask
        </button>
      </form>
    </div>
  );
}
