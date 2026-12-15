"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { VerificationResultPanel } from "@/features/verify/components/result-panel";
import { getVerifyClient } from "@/lib/api/verify-client";
import { formatUtcTimestamp } from "@/lib/utils/format";
import { ApiError } from "@/types/error";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = params.id;
  const client = React.useMemo(() => getVerifyClient(), []);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["verify-case", caseId],
    queryFn: () => client.getCase(caseId),
    enabled: Boolean(caseId),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="p-8 text-center text-sm text-slate-500">
        Loading verification case...
      </div>
    );
  }

  if (error || !data) {
    const errMsg =
      error instanceof ApiError
        ? `${error.status}: ${error.detail || error.title}`
        : error instanceof Error
          ? error.message
          : "Case not found.";

    return (
      <Card>
        <CardContent className="space-y-3 p-8 text-center">
          <p className="text-sm font-medium text-rose-700">{errMsg}</p>
          <div className="flex justify-center gap-2">
            <Link href="/verify">
              <Button variant="secondary" size="sm">
                Back to cases
              </Button>
            </Link>
            <Button size="sm" onClick={() => void refetch()}>
              Retry
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/verify"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Rakshak Verify / Cases / {data.order_id}
        </Link>
        <h1 className="mt-1 font-mono text-xl font-semibold tracking-tight text-slate-900">
          {data.order_id}
        </h1>
      </div>

      <VerificationResultPanel data={data} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <Card>
            <CardHeader>
              <CardTitle>Uploaded evidence</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              {!data.evidence || data.evidence.length === 0 ? (
                <p className="p-5 text-sm text-slate-500">
                  No evidence links returned for this verification.
                </p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {data.evidence.map((ev) => (
                    <div key={ev.evidence_id} className="space-y-2 p-5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-medium text-slate-900">
                          {ev.evidence_id}
                          {ev.filename ? ` · ${ev.filename}` : ""}
                        </span>
                        <Badge tone="slate">Private evidence</Badge>
                      </div>
                      <p className="break-all font-mono text-[11px] text-slate-600">
                        SHA-256: {ev.sha256 || "Unavailable"}
                      </p>
                      <p className="font-mono text-[11px] text-slate-400">
                        {formatUtcTimestamp(ev.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-6">
          <Card>
            <CardHeader>
              <CardTitle>Audit timeline</CardTitle>
            </CardHeader>
            <CardContent className="p-5 text-xs text-slate-500">
              {data.audit_events?.length ? (
                <ol className="space-y-4">
                  {data.audit_events.map((event) => (
                    <li key={event.id} className="border-l-2 border-slate-200 pl-3">
                      <p className="font-medium text-slate-900">{event.action.replaceAll("_", " ")}</p>
                      {event.new_state && <p className="mt-1">{event.new_state}</p>}
                      <time className="mt-1 block font-mono">{formatUtcTimestamp(event.created_at)}</time>
                    </li>
                  ))}
                </ol>
              ) : "No audit events recorded yet."}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
