"use client";

import * as React from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EvidenceDropzone } from "@/features/verify/components/evidence-dropzone";
import { ProcessingPanel, type ProcessingStepState } from "@/features/verify/components/processing-panel";
import { VerificationResultPanel } from "@/features/verify/components/result-panel";
import { getVerifyClient } from "@/lib/api/verify-client";
import { createCaseSchema, inrToPaise, type CreateCaseFormValues } from "@/lib/validation/verify";
import { ApiError } from "@/types/error";
import type { Evidence, VerificationCase } from "@/types/verify";

export function VerifyWorkflow() {
  const client = React.useMemo(() => getVerifyClient(), []);
  const [stage, setStage] = React.useState(1);
  const [file, setFile] = React.useState<File | null>(null);
  const [activeCase, setActiveCase] = React.useState<VerificationCase | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [extractionStatus, setExtractionStatus] = React.useState<string | null>(null);
  const [isRunning, setIsRunning] = React.useState(false);
  const [steps, setSteps] = React.useState<ProcessingStepState>({
    extraction: "idle", providerLookup: "idle", reconciliation: "idle",
  });
  const running = React.useRef(false);
  const created = React.useRef<VerificationCase | null>(null);
  const uploaded = React.useRef<Evidence | null>(null);
  const createKey = React.useRef<string | null>(null);
  const analysisKey = React.useRef<string | null>(null);
  const { register, trigger, getValues, reset, formState: { errors } } = useForm<CreateCaseFormValues>({
    resolver: zodResolver(createCaseSchema),
    defaultValues: { order_id: "", amount_inr: "", currency: "INR" },
  });

  const run = async () => {
    if (running.current || !file) return;
    running.current = true;
    setIsRunning(true);
    setError(null);
    setStage(3);
    setSteps({ extraction: "running", providerLookup: "running", reconciliation: "running" });
    try {
      const values = getValues();
      createKey.current ??= crypto.randomUUID();
      if (!created.current) {
        created.current = await client.createCase({
          order_id: values.order_id.trim(), amount_paise: inrToPaise(values.amount_inr),
          idempotency_key: createKey.current,
        });
      }
      if (!uploaded.current) {
        uploaded.current = await client.uploadEvidence(created.current.verification_id, file);
      }
      analysisKey.current ??= crypto.randomUUID();
      const result = await client.analyzeCase(
        created.current.verification_id, uploaded.current.evidence_id, analysisKey.current,
      );
      analysisKey.current = null; // A deliberate later retry makes a fresh provider lookup.
      setActiveCase(result.case_data);
      setExtractionStatus(result.extraction_status);
      setSteps({
        extraction: result.extraction_status === "EXTRACTED" ? "done" : "unavailable",
        providerLookup: result.provider_lookup_status === "UNAVAILABLE" ? "unavailable" : "done",
        reconciliation: "done",
      });
      setStage(4);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail || err.title : "Verification could not be completed.");
      setSteps({ extraction: "error", providerLookup: "error", reconciliation: "error" });
    } finally {
      running.current = false;
      setIsRunning(false);
    }
  };

  const startOver = () => {
    reset();
    created.current = null; uploaded.current = null;
    createKey.current = null; analysisKey.current = null;
    setActiveCase(null); setFile(null); setError(null); setExtractionStatus(null); setStage(1);
  };

  return (
    <div className="space-y-6">
      <div>
        <Link href="/verify" className="text-sm text-slate-500">← All verification cases</Link>
        <h1 className="mt-2 text-xl font-semibold">New payment verification</h1>
      </div>
      <nav aria-label="Verification progress" className="rounded-lg border bg-white p-4">
        <ol className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          {["Case details", "Evidence upload", "Processing", "Result"].map((label, index) => (
            <li key={label} aria-current={stage === index + 1 ? "step" : undefined}
                className={stage === index + 1 ? "font-semibold text-blue-700" : "text-slate-500"}>
              {index + 1}. {label}
            </li>
          ))}
        </ol>
      </nav>
      {stage === 1 && (
        <Card>
          <CardHeader><CardTitle>Transaction details</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label htmlFor="order_id" className="text-sm">Order ID</label>
              <Input id="order_id" placeholder="ORD_2026_90421" {...register("order_id")} />
              {errors.order_id && <p role="alert" className="text-sm text-rose-600">{errors.order_id.message}</p>}
            </div>
            <div>
              <label htmlFor="amount_inr" className="text-sm">Amount (INR)</label>
              <Input id="amount_inr" inputMode="decimal" placeholder="1499.00" {...register("amount_inr")} />
              {errors.amount_inr && <p role="alert" className="text-sm text-rose-600">{errors.amount_inr.message}</p>}
            </div>
            <Button onClick={async () => { if (await trigger()) setStage(2); }}>Continue to evidence</Button>
          </CardContent>
        </Card>
      )}
      {stage === 2 && (
        <Card>
          <CardHeader><CardTitle>Supporting evidence</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-slate-600">
              Upload a receipt or payment screenshot. Extracted details are supporting evidence;
              payment confirmation comes from the provider.
            </p>
            <EvidenceDropzone file={file} onFileChange={setFile} disabled={isRunning} />
            <div className="flex justify-between">
              <Button variant="secondary" onClick={() => setStage(1)}>Back</Button>
              <Button disabled={!file || isRunning} onClick={() => void run()}>Upload & verify</Button>
            </div>
          </CardContent>
        </Card>
      )}
      {stage === 3 && (
        <div className="space-y-4">
          <ProcessingPanel steps={steps} error={error} retrying={isRunning} onRetry={() => void run()} />
          {error && <Button variant="secondary" onClick={startOver}>Start a new case</Button>}
        </div>
      )}
      {stage === 4 && activeCase && (
        <div className="space-y-4">
          {extractionStatus && extractionStatus !== "EXTRACTED" && (
            <p role="status" className="rounded border border-amber-200 bg-amber-50 p-3 text-sm">
              Receipt extraction: {extractionStatus.toLowerCase().replaceAll("_", " ")}.
              The payment result below is based on the provider lookup.
            </p>
          )}
          <VerificationResultPanel data={activeCase} retrying={isRunning} onRetry={() => void run()} />
          <div className="flex gap-3">
            <Link href={`/verify/${activeCase.verification_id}`}><Button variant="secondary">Inspect full case</Button></Link>
            <Button onClick={startOver}>Verify another payment</Button>
          </div>
        </div>
      )}
    </div>
  );
}
