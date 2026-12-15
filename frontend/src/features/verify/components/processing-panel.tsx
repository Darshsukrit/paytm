"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Clock, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export interface ProcessingStepState {
  extraction: "idle" | "running" | "done" | "skipped" | "unavailable" | "error";
  providerLookup: "idle" | "running" | "done" | "unavailable" | "error";
  reconciliation: "idle" | "running" | "done" | "error";
}

export function ProcessingPanel({
  steps,
  error,
  onRetry,
  retrying,
}: {
  steps: ProcessingStepState;
  error?: string | null;
  onRetry?: () => void;
  retrying?: boolean;
}) {
  const renderIcon = (status: string) => {
    if (status === "done") {
      return <CheckCircle2 className="h-4 w-4 text-emerald-600" />;
    }
    if (status === "running") {
      return <Clock className="h-4 w-4 animate-pulse text-[#1D6FE8]" />;
    }
    if (status === "error" || status === "unavailable") {
      return <AlertTriangle className="h-4 w-4 text-amber-600" />;
    }
    return <span className="h-2 w-2 rounded-full bg-slate-300" />;
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Stage 3 — Server processing</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          <div className="flex items-center justify-between px-4 py-3 text-sm">
            <span className="text-slate-700">
              1. Supporting evidence extraction
            </span>
            <span className="flex items-center gap-2 font-mono text-xs text-slate-600">
              {renderIcon(steps.extraction)}
              {steps.extraction.toUpperCase()}
            </span>
          </div>
          <div className="flex items-center justify-between px-4 py-3 text-sm">
            <span className="text-slate-700">
              2. Authoritative provider status lookup
            </span>
            <span className="flex items-center gap-2 font-mono text-xs text-slate-600">
              {renderIcon(steps.providerLookup)}
              {steps.providerLookup.toUpperCase()}
            </span>
          </div>
          <div className="flex items-center justify-between px-4 py-3 text-sm">
            <span className="text-slate-700">
              3. Deterministic backend reconciliation
            </span>
            <span className="flex items-center gap-2 font-mono text-xs text-slate-600">
              {renderIcon(steps.reconciliation)}
              {steps.reconciliation.toUpperCase()}
            </span>
          </div>
        </div>

        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
          OCR and AI extraction are supporting evidence only. Only an
          authoritative backend provider reconciliation can issue VERIFIED.
        </p>

        {error ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
          >
            <span>{error}</span>
            {onRetry ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={onRetry}
                disabled={retrying}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </Button>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
