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
    <div className="card flex h-full flex-col overflow-hidden">
      <div className="flex items-center gap-2 border-b border-[#e7e9ee] bg-[#f8f9fc] px-4 py-2.5">
        <div className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-[#0b57d0] to-[#6941c6] text-[10px] font-bold text-white">
          AI
        </div>
        <span className="text-xs font-semibold uppercase tracking-wider text-[#667085]">
          Inspector Copilot · grounded, deterministic
        </span>
      </div>
      <div className="scrollbar-thin flex-1 space-y-3 overflow-y-auto px-4 py-3 text-sm" style={{ maxHeight: 420 }}>
        {messages.map((m, i) => (
          <div
            key={i}
            className={
              m.role === "user"
                ? "ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-[#0b57d0] px-3 py-2 text-white"
                : "max-w-[92%] rounded-2xl rounded-bl-md border border-[#e7e9ee] bg-[#f8f9fc] px-3 py-2"
            }
          >
            {m.role === "copilot" ? (
              <div className="mb-1 flex items-center gap-2 text-[10px] uppercase tracking-wider text-[#98a2b3]">
                copilot
                {m.grounded === true ? (
                  <span className="chip bg-[#e2f4e9] text-[#1a7f37]">grounded</span>
                ) : m.grounded === false ? (
                  <span className="chip bg-[#fef4d9] text-[#9a6b00]">ungrounded</span>
                ) : null}
              </div>
            ) : null}
            <div className="whitespace-pre-wrap leading-relaxed text-[#344054]">{m.text}</div>
          </div>
        ))}
        {busy ? (
          <div className="flex items-center gap-1.5 text-xs text-[#98a2b3]">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#0b57d0]" />
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#0b57d0] [animation-delay:150ms]" />
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#0b57d0] [animation-delay:300ms]" />
            copilot is checking records…
          </div>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-1.5 border-t border-[#e7e9ee] bg-white px-3 py-2">
        {suggestions.map((s) => (
          <button
            key={s}
            onClick={() => ask(s)}
            className="chip cursor-pointer border-[#e7e9ee] bg-[#f8f9fc] text-[#667085] transition-colors hover:border-[#aab4c5] hover:bg-[#f2f4f7] hover:text-[#101828]"
          >
            {s}
          </button>
        ))}
      </div>
      <form
        className="flex gap-2 border-t border-[#e7e9ee] p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
      >
        <label className="sr-only" htmlFor="copilot-input">Ask the copilot</label>
        <input
          id="copilot-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about this case…"
          className="field flex-1 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-[#0b57d0] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#0a4cb3] disabled:opacity-50"
        >
          Ask
        </button>
      </form>
    </div>
  );
}
