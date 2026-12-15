"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, FileCheck2, Info, Plus, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/lib/auth/auth-context";
import { formatUtcTimestamp } from "@/lib/utils/format";

export default function DashboardPage() {
  const { user } = useAuth();
  const router = useRouter();
  const [lookupId, setLookupId] = React.useState("");

  const handleLookup = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = lookupId.trim();
    if (trimmed) {
      router.push(`/verify/${encodeURIComponent(trimmed)}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Merchant overview
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Signed in as{" "}
            <span className="font-medium text-slate-900">{user?.username}</span>{" "}
            · <span className="font-mono text-xs">{user?.merchant_id}</span> (
            {user?.role})
          </p>
        </div>
        <Link href="/verify/new">
          <Button>
            <Plus className="h-4 w-4" />
            New verification
          </Button>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Authenticated merchant context</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-slate-100 text-xs">
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-slate-500">Operator</dt>
                <dd className="font-medium text-slate-900">{user?.username}</dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-slate-500">Merchant ID</dt>
                <dd className="font-mono text-slate-900">{user?.merchant_id}</dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-slate-500">Role</dt>
                <dd className="font-mono text-slate-900">{user?.role}</dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-slate-500">Account status</dt>
                <dd>
                  <Badge tone={user?.is_active ? "emerald" : "rose"}>
                    {user?.is_active ? "Active" : "Inactive"}
                  </Badge>
                </dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-slate-500">Provisioned</dt>
                <dd className="font-mono text-slate-700">
                  {user?.created_at ? formatUtcTimestamp(user.created_at) : "—"}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <FileCheck2 className="h-4 w-4 text-slate-500" />
              Verification operations & telemetry
            </CardTitle>
            <Link
              href="/verify"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#0066FF] hover:underline"
            >
              Case management
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-start gap-3 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
              <div className="space-y-1">
                <p className="font-semibold text-slate-900">
                  Aggregate case metrics unavailable
                </p>
                <p className="leading-relaxed text-slate-600">
                  Live verification counts and recent case lists require{" "}
                  <code className="font-mono">GET /api/v1/verify/cases</code> on
                  the backend. No fabricated counts or placeholder rows are
                  displayed.
                </p>
              </div>
            </div>

            <form onSubmit={handleLookup} className="space-y-2">
              <label
                htmlFor="dashboard-case-lookup"
                className="block text-xs font-medium text-slate-700"
              >
                Direct case lookup by Verification ID
              </label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <Input
                    id="dashboard-case-lookup"
                    value={lookupId}
                    onChange={(e) => setLookupId(e.target.value)}
                    placeholder="Enter verification_id (GET /v1/verify/{id})"
                    className="pl-9 font-mono text-xs"
                  />
                </div>
                <Button type="submit" variant="secondary" disabled={!lookupId.trim()}>
                  Lookup
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
