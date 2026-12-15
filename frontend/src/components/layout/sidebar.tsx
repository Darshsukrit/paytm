"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bell,
  FileCheck2,
  LayoutDashboard,
  Scale,
  Settings,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils/cn";
import type { UserResponse } from "@/types/auth";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const WORKSPACE_NAV: NavItem[] = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "Rakshak Verify", href: "/verify", icon: FileCheck2 },
  { label: "Rakshak Shield", href: "/shield", icon: ShieldAlert, badge: "Deferred" },
  { label: "Rakshak Resolve", href: "/resolve", icon: Scale, badge: "Deferred" },
];

const SYSTEM_NAV: NavItem[] = [
  { label: "Notifications", href: "/notifications", icon: Bell },
  { label: "Settings", href: "/settings", icon: Settings },
];

export function Sidebar({
  user,
  mobileOpen,
  onCloseMobile,
}: {
  user: UserResponse;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const pathname = usePathname();

  const renderLinks = (items: NavItem[]) =>
    items.map((item) => {
      const active =
        item.href === "/verify"
          ? pathname === "/verify" || pathname.startsWith("/verify/")
          : pathname === item.href || pathname.startsWith(`${item.href}/`);
      const Icon = item.icon;
      return (
        <Link
          key={item.href}
          href={item.href}
          onClick={onCloseMobile}
          className={cn(
            "group relative flex items-center justify-between rounded-md px-3 py-2 text-[13px] transition-colors",
            active
              ? "bg-[#14375C] font-medium text-white"
              : "text-slate-300 hover:bg-white/[0.06] hover:text-white"
          )}
        >
          {active ? (
            <span
              aria-hidden="true"
              className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-r bg-[#38BDF8]"
            />
          ) : null}
          <span className="flex items-center gap-2.5">
            <Icon
              className={cn(
                "h-4 w-4 shrink-0",
                active ? "text-[#38BDF8]" : "text-slate-400 group-hover:text-slate-200"
              )}
            />
            <span>{item.label}</span>
          </span>
          {item.badge ? (
            <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
              {item.badge}
            </span>
          ) : null}
        </Link>
      );
    });

  const content = (
    <div className="flex h-full w-60 flex-col bg-[#0A1D33] text-slate-100">
      <div className="flex h-14 items-center justify-between border-b border-white/10 px-4">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#0066FF] text-white">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="leading-tight">
            <p className="text-sm font-semibold tracking-tight text-white">
              Paytm Rakshak
            </p>
            <p className="text-[11px] text-slate-400">Merchant security</p>
          </div>
        </Link>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="rounded-md p-1 text-slate-300 hover:bg-white/10 lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-6 overflow-y-auto px-2.5 py-4">
        <div className="space-y-0.5">
          <p className="px-3 pb-1.5 text-[11px] font-medium text-slate-400">
            Merchant workspace
          </p>
          {renderLinks(WORKSPACE_NAV)}
        </div>

        <div className="space-y-0.5">
          <p className="px-3 pb-1.5 text-[11px] font-medium text-slate-400">
            Account & alerts
          </p>
          {renderLinks(SYSTEM_NAV)}
        </div>
      </nav>

      <div className="border-t border-white/10 px-3.5 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#14375C] font-mono text-xs font-medium text-sky-200">
            {user.username.slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-white">
              {user.username}
            </p>
            <p className="truncate font-mono text-[11px] text-slate-400">
              {user.merchant_id} · {user.role}
            </p>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block lg:shrink-0">{content}</aside>
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60"
            onClick={onCloseMobile}
          />
          <div className="relative z-10 h-full">{content}</div>
        </div>
      ) : null}
    </>
  );
}
