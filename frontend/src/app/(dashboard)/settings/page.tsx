"use client";

import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth/auth-context";
import { formatUtcTimestamp } from "@/lib/utils/format";

export default function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Settings & profile
        </h1>
        <p className="mt-0.5 text-sm text-slate-600">
          Authenticated operator details from <code className="font-mono text-xs">GET /auth/me</code>.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>User profile</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-slate-100 text-xs">
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">User ID</dt>
                <dd className="font-mono text-slate-900">{user?.id}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Username</dt>
                <dd className="font-medium text-slate-900">{user?.username}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Merchant ID</dt>
                <dd className="font-mono text-slate-900">{user?.merchant_id}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Role</dt>
                <dd className="font-mono text-slate-900">{user?.role}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Status</dt>
                <dd>
                  <Badge tone={user?.is_active ? "emerald" : "rose"}>
                    {user?.is_active ? "Active" : "Inactive"}
                  </Badge>
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Created</dt>
                <dd className="font-mono text-slate-700">
                  {user?.created_at ? formatUtcTimestamp(user.created_at) : "—"}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Backend connection</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-slate-600">
            <div className="flex items-center justify-between">
              <span>Verification adapter</span>
              <Badge tone="teal">BackendVerifyAdapter (BFF)</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Session storage</span>
              <span className="font-mono text-slate-900">HttpOnly cookie</span>
            </div>
            <p className="leading-relaxed text-slate-500">
              All API requests are proxied server-side through Next.js BFF route
              handlers so JWT access tokens are never exposed to browser
              JavaScript.
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
