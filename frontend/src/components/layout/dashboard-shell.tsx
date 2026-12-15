"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { getVerifyClient } from "@/lib/api/verify-client";
import { useAuth } from "@/lib/auth/auth-context";

function resolveSectionTitle(pathname: string): string {
  if (pathname.startsWith("/verify/new")) return "Rakshak Verify · New case";
  if (pathname.startsWith("/verify/")) return "Rakshak Verify · Case detail";
  if (pathname === "/verify") return "Rakshak Verify · Cases";
  if (pathname.startsWith("/notifications")) return "Notifications";
  if (pathname.startsWith("/shield")) return "Rakshak Shield";
  if (pathname.startsWith("/resolve")) return "Rakshak Resolve";
  if (pathname.startsWith("/settings")) return "Settings & profile";
  return "Overview";
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, isLoading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = React.useState(false);

  const client = React.useMemo(() => getVerifyClient(), []);

  React.useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, user, router]);

  if (isLoading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F9FC]">
        <div className="space-y-2 text-center">
          <div className="mx-auto h-7 w-7 animate-pulse rounded-md bg-[#0A1D33]" />
          <p className="text-sm text-slate-600">Verifying merchant session...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[#F7F9FC]">
      <Sidebar
        user={user}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          title={resolveSectionTitle(pathname)}
          adapterMode={client.mode}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onLogout={logout}
        />
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
