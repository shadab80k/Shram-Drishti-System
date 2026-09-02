"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { DEMO_TOKENS, getRole, setRole } from "@/lib/api";
import {
  IconBook,
  IconDoc,
  IconFactory,
  IconFlag,
  IconHome,
  IconMenu,
  IconShield,
} from "@/components/icons";

const NAV = [
  { href: "/", label: "Overview", icon: IconHome },
  { href: "/establishments", label: "Establishments", icon: IconFactory },
  { href: "/findings", label: "Findings", icon: IconFlag },
  { href: "/documents", label: "Documents", icon: IconDoc },
  { href: "/kb", label: "Knowledge Base", icon: IconBook },
  { href: "/audit", label: "Audit Trail", icon: IconShield },
];

function Logo() {
  return (
    <Link href="/" className="flex items-center gap-3 px-5 py-5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#0b57d0]">
        <svg viewBox="0 0 24 24" className="h-5.5 w-5.5 h-[22px] w-[22px]" fill="none" stroke="#fff" strokeWidth={1.7} aria-hidden="true">
          <circle cx="12" cy="12" r="8.5" />
          {Array.from({ length: 12 }).map((_, i) => {
            const a = (i * Math.PI) / 6;
            return (
              <line
                key={i}
                x1={12 + 3 * Math.cos(a)}
                y1={12 + 3 * Math.sin(a)}
                x2={12 + 8.5 * Math.cos(a)}
                y2={12 + 8.5 * Math.sin(a)}
                strokeWidth={0.7}
              />
            );
          })}
        </svg>
      </span>
      <span className="min-w-0 leading-tight">
        <span className="block truncate text-[15px] font-bold tracking-tight text-[#101828]">
          Shram-Drishti <span className="text-[#0b57d0]">AI</span>
        </span>
        <span className="block truncate text-[11px] font-medium text-[#98a2b3]">
          Inspection Intelligence
        </span>
      </span>
    </Link>
  );
}

function RoleSwitcher() {
  const [role, setRoleState] = useState("inspector");
  useEffect(() => {
    setRoleState(getRole());
  }, []);
  return (
    <div className="px-4 pb-4">
      <label
        htmlFor="role-switcher"
        className="mb-1.5 block text-[10px] font-semibold uppercase tracking-wider text-[#98a2b3]"
      >
        Demo role (RBAC)
      </label>
      <select
        id="role-switcher"
        value={role}
        onChange={(e) => setRole(e.target.value)}
        className="field w-full cursor-pointer px-2.5 py-2 text-xs font-medium text-[#344054]"
        title="Switch demo role (RBAC demonstration)"
      >
        {Object.entries(DEMO_TOKENS).map(([key, v]) => (
          <option key={key} value={key}>
            {v.label}
          </option>
        ))}
      </select>
      <p className="mt-3 flex items-center gap-1.5 text-[10px] font-medium text-[#98a2b3]">
        <span className="h-1.5 w-1.5 rounded-full bg-[#12b76a]" aria-hidden="true" />
        Offline AI · synthetic demo data
      </p>
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  // close the mobile drawer after navigation
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  const linkCls = (active: boolean) =>
    `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
      active
        ? "bg-[#eaf1fd] text-[#0b57d0]"
        : "text-[#475467] hover:bg-[#f2f4f7] hover:text-[#101828]"
    }`;

  return (
    <>
      {/* mobile top bar */}
      <div className="sticky top-0 z-40 flex items-center justify-between border-b border-[#e7e9ee] bg-white/95 px-4 py-2.5 backdrop-blur lg:hidden">
        <Logo />
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={open}
          className="rounded-lg p-2 text-[#475467] transition-colors hover:bg-[#f2f4f7]"
        >
          <IconMenu />
        </button>
      </div>

      {/* mobile drawer overlay */}
      {open && (
        <div
          className="fixed inset-0 z-40 bg-[#101828]/35 lg:hidden"
          onClick={() => setOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* sidebar (fixed; drawer on mobile, permanent on desktop) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col border-r border-[#e7e9ee] bg-white transition-transform duration-200 ease-out lg:translate-x-0 ${
          open ? "translate-x-0 shadow-2xl" : "-translate-x-full"
        }`}
        aria-label="Primary navigation"
      >
        <div className="hidden lg:block">
          <Logo />
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-2">
          {NAV.map((item) => {
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={linkCls(active)}
              >
                <Icon className={`h-5 w-5 ${active ? "text-[#0b57d0]" : "text-[#98a2b3] group-hover:text-[#475467]"}`} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[#eef0f3] pt-3">
          <RoleSwitcher />
        </div>
      </aside>
    </>
  );
}
