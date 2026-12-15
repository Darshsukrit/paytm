"use client";

import * as React from "react";
import Link from "next/link";
import { Bell, LogOut, Menu } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function Topbar({
  title,
  onOpenMobileMenu,
  onLogout,
}: {
  title: string;
  adapterMode?: "mock" | "backend";
  onOpenMobileMenu: () => void;
  onLogout: () => Promise<void>;
}) {
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation"
          className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>
        <span className="text-sm font-semibold tracking-tight text-slate-900">
          {title}
        </span>
      </div>

      <div className="flex items-center gap-2.5">
        <Badge tone="teal">
          <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
          <span className="hidden sm:inline">Backend API</span>
          <span className="sm:hidden">API</span>
        </Badge>

        <Link
          href="/notifications"
          aria-label="Notifications"
          className="rounded-md border border-slate-200 p-1.5 text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900"
        >
          <Bell className="h-4 w-4" />
        </Link>

        <Button
          variant="secondary"
          size="sm"
          onClick={() => void onLogout()}
          title="Sign out"
        >
          <LogOut className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Sign out</span>
        </Button>
      </div>
    </header>
  );
}
