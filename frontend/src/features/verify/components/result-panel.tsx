"use client";

import * as React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  CopyCheck,
  HelpCircle,
  RefreshCw,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { VerificationStateBadge } from "@/features/verify/components/state-badge";
import { VERIFICATION_STATE_META } from "@/features/verify/state-meta";
import { formatPaiseToInr, formatUtcTimestamp } from "@/lib/utils/format";
import type { VerificationCase, VerificationState } from "@/types/verify";

const BANNER_STYLES: Record<
  VerificationState,
  {
    wrapper: string;
    icon: React.ComponentType<{ className?: string }>;
    iconColor: string;
  }
> = {
  VERIFIED: {
    wrapper: "border-emerald-200 bg-emerald-50/70",
    icon: CheckCircle2,
    iconColor: "text-emerald-600",
  },
  PENDING: {
    wrapper: "border-amber-200 bg-amber-50/70",
    icon: Clock,
    iconColor: "text-amber-600",
  },
  MISMATCH: {
    wrapper: "border-rose-200 bg-rose-50/70",
    icon: AlertTriangle,
    iconColor: "text-rose-600",
  },
  NOT_FOUND: {
    wrapper: "border-slate-300 bg-slate-100/70",
    icon: AlertCircle,
    iconColor: "text-slate-600",
  },
  POSSIBLE_DUPLICATE: {
    wrapper: "border-orange-200 bg-orange-50/70",
    icon: CopyCheck,
    iconColor: "text-orange-600",
  },
  UNVERIFIABLE: {
    wrapper: "border-indigo-200 bg-indigo-50/70",
    icon: HelpCircle,
    iconColor: "text-indigo-600",
  },
  PROVIDER_UNAVAILABLE: {
    wrapper: "border-slate-300 bg-slate-100/80",
    icon: WifiOff,
    iconColor: "text-slate-600",
  },
};

export function VerificationResultPanel({
  data,
  onRetry,
  retrying,
}: {
  data: VerificationCase;
  onRetry?: () => void;
  retrying?: boolean;
}) {
  const meta = VERIFICATION_STATE_META[data.state];
  const banner = BANNER_STYLES[data.state];
  const StatusIcon = banner.icon;
  const isRealVerified = data.state === "VERIFIED" && !data.is_simulated;

  return (
    <div className="space-y-4">
      <div
        className={`rounded-lg border p-5 ${banner.wrapper}`}
      >
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <StatusIcon className={`mt-0.5 h-5 w-5 shrink-0 ${banner.iconColor}`} />
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <VerificationStateBadge state={data.state} />
                {data.is_simulated ? (
                  <Badge tone="amber">Simulated (Local Test Adapter)</Badge>
                ) : null}
              </div>
              <p className="text-sm text-slate-800">{meta.summary}</p>
            </div>
          </div>

          <div className="shrink-0 border-t border-slate-200/80 pt-3 sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0">
            <p className="text-[11px] font-medium text-slate-500">
              Reason code
            </p>
            <p className="mt-1 font-mono text-xs font-semibold text-slate-900">
              {data.reason_code || "UNSPECIFIED"}
            </p>
          </div>
        </div>

        {isRealVerified ? (
          <div className="mt-3.5 flex items-center gap-2 rounded-md border border-emerald-200 bg-white/80 px-3 py-2 text-xs text-emerald-800">
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>
              Payment confirmed by authoritative backend provider lookup.
            </span>
          </div>
        ) : null}

        {data.error_message ? (
          <div className="mt-3 rounded-md border border-slate-200/80 bg-white/80 px-3 py-2 text-xs text-slate-700">
            <span className="font-mono font-semibold text-slate-900">
              {data.error_code ? `${data.error_code}: ` : ""}
            </span>
            {data.error_message}
          </div>
        ) : null}
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Transaction details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-slate-100 text-xs">
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Order ID</dt>
                <dd className="font-mono font-medium text-slate-900">
                  {data.order_id}
                </dd>
              </div>
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Amount</dt>
                <dd className="font-mono font-semibold tabular-nums text-slate-900">
                  {formatPaiseToInr(data.amount_paise)}{" "}
                  <span className="font-normal text-slate-500">
                    ({data.amount_paise} paise)
                  </span>
                </dd>
              </div>
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Provider reference</dt>
                <dd className="font-mono text-slate-900">
                  {data.provider_order_id || data.payment_reference || "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Verification ID</dt>
                <dd className="font-mono text-slate-700">
                  {data.verification_id}
                </dd>
              </div>
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Provider source</dt>
                <dd className="font-mono text-slate-700">
                  {data.provider_source}
                </dd>
              </div>
              <div className="flex items-center justify-between py-2">
                <dt className="text-slate-500">Updated</dt>
                <dd className="font-mono text-slate-700">
                  {formatUtcTimestamp(data.updated_at)}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Next action & supporting evidence</CardTitle>
            {data.state === "PROVIDER_UNAVAILABLE" && onRetry ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={onRetry}
                disabled={retrying}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry lookup
              </Button>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-slate-700">{meta.nextAction}</p>

            {data.extracted_claim ? (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold text-slate-800">
                    Extracted screenshot fields
                  </p>
                  <Badge tone="neutral">Untrusted — Supporting only</Badge>
                </div>
                <dl className="mt-2.5 grid grid-cols-2 gap-2.5 text-xs">
                  <div>
                    <dt className="text-slate-500">UTR / Ref</dt>
                    <dd className="mt-0.5 font-mono text-slate-900">
                      {data.extracted_claim.utr_reference || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Extracted amount</dt>
                    <dd className="mt-0.5 font-mono text-slate-900">
                      {data.extracted_claim.amount || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Beneficiary</dt>
                    <dd className="mt-0.5 text-slate-900">
                      {data.extracted_claim.beneficiary_name || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Model</dt>
                    <dd className="mt-0.5 font-mono text-slate-900">
                      {data.extracted_claim.model_name || "—"}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : (
              <p className="rounded-md border border-dashed border-slate-200 px-3 py-2.5 text-xs text-slate-500">
                No extracted screenshot fields attached to this case.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
