"use client";

import * as React from "react";
import { AlertCircle, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function ShieldPage() {
  const [smsText, setSmsText] = React.useState("");
  const [qrPayload, setQrPayload] = React.useState("");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Rakshak Shield
            </h1>
            <Badge tone="neutral">Backend unavailable · Deferred</Badge>
          </div>
          <p className="mt-0.5 text-sm text-slate-600">
            Suspicious payment message and QR context inspection.
          </p>
        </div>
      </div>

      <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-900">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <div className="space-y-1">
          <p className="font-semibold">
            Shield analysis endpoints are currently unavailable
          </p>
          <p className="leading-relaxed">
            Backend <code className="font-mono">/shield/*</code> routes lack
            authentication and repository wiring, and Rakshak Verify must pass
            end-to-end tests first. No fraud scores or classifications are
            simulated here.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-7">
          <Card>
            <CardHeader>
              <CardTitle>Suspicious message analysis</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="shield-sms"
                  className="block text-xs font-medium text-slate-700"
                >
                  SMS / WhatsApp message text
                </label>
                <textarea
                  id="shield-sms"
                  rows={4}
                  value={smsText}
                  onChange={(e) => setSmsText(e.target.value)}
                  placeholder="Paste suspicious payment request text..."
                  className="w-full rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1D6FE8]"
                />
              </div>
              <Button disabled title="Shield backend endpoint unavailable">
                Analyze message (unavailable)
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>QR context inspection</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="shield-qr"
                  className="block text-xs font-medium text-slate-700"
                >
                  UPI QR payload string
                </label>
                <Input
                  id="shield-qr"
                  value={qrPayload}
                  onChange={(e) => setQrPayload(e.target.value)}
                  placeholder="upi://pay?pa=..."
                  className="font-mono text-xs"
                />
              </div>
              <Button disabled title="Shield backend endpoint unavailable">
                Inspect QR payload (unavailable)
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-slate-500" />
              Advisory risk assessment
            </CardTitle>
          </CardHeader>
          <CardContent className="py-10 text-center text-xs text-slate-500">
            No risk assessment available. Connect authenticated{" "}
            <code className="font-mono">POST /api/v1/shield/analyze</code> to
            display deterministic backend indicators.
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
