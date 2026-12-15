"use client";

import * as React from "react";
import { AlertCircle, Scale } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function ResolvePage() {
  const [reference, setReference] = React.useState("");
  const [complaintText, setComplaintText] = React.useState("");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Rakshak Resolve
            </h1>
            <Badge tone="neutral">Backend unavailable · Deferred</Badge>
          </div>
          <p className="mt-0.5 text-sm text-slate-600">
            Merchant grievance intake and manual escalation tracking.
          </p>
        </div>
      </div>

      <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-900">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <div className="space-y-1">
          <p className="font-semibold">
            Resolve grievance endpoints are currently unavailable
          </p>
          <p className="leading-relaxed">
            Backend <code className="font-mono">/resolve/*</code> routes lack
            authentication and database persistence. No refund promises,
            complaint statuses, or RBI turnaround rules are simulated here.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Complaint intake</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="resolve-ref"
                className="block text-xs font-medium text-slate-700"
              >
                Associated verification or transaction reference
              </label>
              <Input
                id="resolve-ref"
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                placeholder="ver_... or order_id"
                className="font-mono text-xs"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="resolve-complaint"
                className="block text-xs font-medium text-slate-700"
              >
                Complaint description
              </label>
              <textarea
                id="resolve-complaint"
                rows={4}
                value={complaintText}
                onChange={(e) => setComplaintText(e.target.value)}
                placeholder="Describe the payment discrepancy for manual review..."
                className="w-full rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1D6FE8]"
              />
            </div>

            <Button disabled title="Resolve backend endpoint unavailable">
              Submit complaint for manual escalation (unavailable)
            </Button>
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Scale className="h-4 w-4 text-slate-500" />
              Case status & escalation
            </CardTitle>
          </CardHeader>
          <CardContent className="py-10 text-center text-xs text-slate-500">
            No dispute cases loaded. Connect authenticated{" "}
            <code className="font-mono">POST /api/v1/resolve/cases</code> to
            track manual escalations.
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
