"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { DEMO_TOKENS, getRole, setRole } from "@/lib/api";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/establishments", label: "Establishments" },
  { href: "/findings", label: "Findings" },
  { href: "/documents", label: "Documents" },
  { href: "/kb", label: "Knowledge Base" },
  { href: "/audit", label: "Audit Trail" },
];

export function Navbar() {
  const pathname = usePathname();
  // read the role after mount so SSR/hydration always render the same default
  const [role, setRoleState] = useState("inspector");
  useEffect(() => {
    setRoleState(getRole());
  }, []);

  return (
    <header className="sticky top-0 z-50 border-b border-[#1e2a44] bg-[#0b1220]/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1400px] items-center gap-6 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-[#f59e0b] to-[#ea580c] p-1.5">
            <svg viewBox="0 0 24 24" fill="none" stroke="#0b1220" strokeWidth={2.2} aria-hidden="true">
              <path
                d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <circle cx="12" cy="12" r="2.6" fill="#0b1220" stroke="none" />
            </svg>
          </div>
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-wide">
              Shram-Drishti <span className="text-[#60a5fa]">AI</span>
            </div>
            <div className="text-[11px] font-medium tracking-wide text-[#8fa3c0]">
              Inspection Priority Platform
            </div>
          </div>
        </Link>

        <nav className="hidden gap-1 md:flex">
          {NAV.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                  active
                    ? "bg-[#1e2a44] font-semibold text-white"
                    : "text-[#8fa3c0] hover:bg-[#141f36] hover:text-white"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <span className="hidden text-[11px] text-[#8fa3c0] lg:block">
            demo tokens · RBAC
          </span>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="rounded-md border border-[#1e2a44] bg-[#101a2e] px-2 py-1.5 text-xs text-[#e5edf9] outline-none"
            title="Switch demo role (RBAC demonstration)"
          >
            {Object.entries(DEMO_TOKENS).map(([key, v]) => (
              <option key={key} value={key}>
                {v.label}
              </option>
            ))}
          </select>
        </div>
      </div>
    </header>
  );
}
