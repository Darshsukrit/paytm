"use client";

import * as React from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowLeft, ArrowRight, Check, Info } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EvidenceDropzone } from "@/features/verify/components/evidence-dropzone";
import {
  ProcessingPanel,
  type ProcessingStepState,
} from "@/features/verify/components/processing-panel";
import { VerificationResultPanel } from "@/features/verify/components/result-panel";
import { getVerifyClient } from "@/lib/api/verify-client";
import { formatPaiseToInr } from "@/lib/utils/format";
import {
  createCaseSchema,
  type CreateCaseFormValues,
} from "@/lib/validation/verify";
import { ApiError } from "@/types/error";
import type { VerificationCase } from "@/types/verify";

type WorkflowStage = 1 | 2 | 3 | 4;

const STEPS: Array<{ id: WorkflowStage; label: string }> = [
  { id: 1, label: "Case details" },
  { id: 2, label: "Evidence upload" },
  { id: 3, label: "Processing" },
  { id: 4, label: "Result" },
];

export function VerifyWorkflow() {
  const client = React.useMemo(() => getVerifyClient(), []);
  const [stage, setStage] = React.useState<WorkflowStage>(1);
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [activeCase, setActiveCase] = React.useState<VerificationCase | null>(null);
  const [processingError, setProcessingError] = React.useState<string | null>(null);
  const [steps, setSteps] = React.useState<ProcessingStepState>({
    extraction: "idle",
    providerLookup: "idle",
    reconciliation: "idle",
  });
  const [isRunning, setIsRunning] = React.useState(false);

  const {
    register,
    trigger,
    watch,
    getValues,
    reset,
    formState: { errors },
  } = useForm<CreateCaseFormValues>({
    resolver: zodResolver(createCaseSchema),
    defaultValues: {
      order_id: "",
      payment_reference: "",
      amount_inr: "",
      currency: "INR",
      idempotency_key: "",
    },
  });

  const watchedOrder = watch("order_id");
  const watchedAmount = watch("amount_inr");
  const watchedRef = watch("payment_reference");

  const parsedPaise = React.useMemo(() => {
    const n = Number(watchedAmount);
    if (!watchedAmount || !Number.isFinite(n) || n < 0) return null;
    return Math.round(n * 100);
  }, [watchedAmount]);

  const handleContinueToEvidence = async () => {
    const valid = await trigger();
    if (valid) {
      setStage(2);
    }
  };

  const runLookup = async (caseId: string) => {
    setProcessingError(null);
    setSteps({
      extraction: "skipped",
      providerLookup: "running",
      reconciliation: "running",
    });

    try {
      const result = await client.analyzeCase(caseId);
      setActiveCase(result.case_data);
      setSteps({
        extraction: "skipped",
        providerLookup:
          result.provider_lookup_status === "UNAVAILABLE"
            ? "unavailable"
            : "done",
        reconciliation: "done",
      });
      setStage(4);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? `${err.status}: ${err.detail || err.title}`
          : "Verification lookup failed.";
      setProcessingError(msg);
      setSteps({
        extraction: "skipped",
        providerLookup: "error",
        reconciliation: "error",
      });
    }
  };

  const handleSubmitVerification = async () => {
    const values = getValues();
    setIsRunning(true);
    setProcessingError(null);
    setStage(3);
    setSteps({
      extraction: "skipped",
      providerLookup: "running",
      reconciliation: "running",
    });

    try {
      const amountPaise = Math.round(Number(values.amount_inr) * 100);
      const created = await client.createCase({
        order_id: values.order_id,
        payment_reference: values.payment_reference || undefined,
        amount_paise: amountPaise,
        currency: "INR",
        idempotency_key: values.idempotency_key || undefined,
      });
      setActiveCase(created);
      setSteps({
        extraction: "skipped",
        providerLookup:
          created.state === "PROVIDER_UNAVAILABLE" ? "unavailable" : "done",
        reconciliation: "done",
      });
      setStage(4);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? `${err.status}: ${err.detail || err.title}`
          : "Failed to submit verification case to backend.";
      setProcessingError(msg);
      setSteps({
        extraction: "skipped",
        providerLookup: "error",
        reconciliation: "error",
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleReset = () => {
    reset();
    setSelectedFile(null);
    setActiveCase(null);
    setProcessingError(null);
    setSteps({
      extraction: "idle",
      providerLookup: "idle",
      reconciliation: "idle",
    });
    setStage(1);
  };

  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/verify"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Rakshak Verify / New verification
        </Link>
        <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-900">
          New payment verification
        </h1>
      </div>

      <nav
        aria-label="Verification progress"
        className="rounded-lg border border-slate-200 bg-white px-4 py-3"
      >
        <ol className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {STEPS.map((step) => {
            const isComplete = stage > step.id;
            const isCurrent = stage === step.id;
            return (
              <li key={step.id} className="flex items-center gap-2.5">
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-xs font-semibold ${
                    isComplete
                      ? "bg-emerald-600 text-white"
                      : isCurrent
                        ? "bg-[#0066FF] text-white"
                        : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {isComplete ? <Check className="h-3.5 w-3.5" /> : step.id}
                </span>
                <span
                  className={`text-xs font-medium ${
                    isCurrent
                      ? "text-slate-900"
                      : isComplete
                        ? "text-emerald-700"
                        : "text-slate-500"
                  }`}
                >
                  {step.label}
                </span>
              </li>
            );
          })}
        </ol>
      </nav>

      {stage === 4 && activeCase ? (
        <div className="space-y-4">
          <VerificationResultPanel
            data={activeCase}
            retrying={isRunning}
            onRetry={() => void runLookup(activeCase.verification_id)}
          />
          <div className="flex flex-wrap items-center justify-end gap-3">
            <Link href={`/verify/${activeCase.verification_id}`}>
              <Button variant="secondary">Inspect full case</Button>
            </Link>
            <Button onClick={handleReset}>Verify another payment</Button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            {stage === 1 ? (
              <Card>
                <CardHeader>
                  <CardTitle>Stage 1 — Transaction details</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="order_id"
                        className="block text-xs font-medium text-slate-700"
                      >
                        Order ID *
                      </label>
                      <Input
                        id="order_id"
                        placeholder="ORD_2026_90421"
                        {...register("order_id")}
                      />
                      {errors.order_id ? (
                        <p className="text-xs text-rose-600">
                          {errors.order_id.message}
                        </p>
                      ) : null}
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="payment_reference"
                        className="block text-xs font-medium text-slate-700"
                      >
                        Payment reference / UTR (optional)
                      </label>
                      <Input
                        id="payment_reference"
                        placeholder="UTR435019283746"
                        {...register("payment_reference")}
                      />
                      {errors.payment_reference ? (
                        <p className="text-xs text-rose-600">
                          {errors.payment_reference.message}
                        </p>
                      ) : null}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                    <div className="space-y-1.5 sm:col-span-2">
                      <label
                        htmlFor="amount_inr"
                        className="block text-xs font-medium text-slate-700"
                      >
                        Amount (INR) *
                      </label>
                      <Input
                        id="amount_inr"
                        inputMode="decimal"
                        placeholder="1499.00"
                        {...register("amount_inr")}
                      />
                      {errors.amount_inr ? (
                        <p className="text-xs text-rose-600">
                          {errors.amount_inr.message}
                        </p>
                      ) : null}
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="currency"
                        className="block text-xs font-medium text-slate-700"
                      >
                        Currency
                      </label>
                      <Input
                        id="currency"
                        readOnly
                        value="INR"
                        className="bg-slate-50 font-mono"
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="idempotency_key"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Idempotency key (optional)
                    </label>
                    <Input
                      id="idempotency_key"
                      placeholder="idem_9f8a7b6c5d4e3f2a"
                      className="font-mono"
                      {...register("idempotency_key")}
                    />
                    {errors.idempotency_key ? (
                      <p className="text-xs text-rose-600">
                        {errors.idempotency_key.message}
                      </p>
                    ) : null}
                  </div>

                  <div className="flex justify-end border-t border-slate-100 pt-4">
                    <Button
                      type="button"
                      onClick={() => void handleContinueToEvidence()}
                    >
                      Continue to evidence
                      <ArrowRight className="h-4 w-4" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ) : null}

            {stage === 2 ? (
              <Card>
                <CardHeader>
                  <CardTitle>Stage 2 — Supporting evidence (optional)</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex items-start gap-2.5 rounded-md border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-900">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <div>
                      <p className="font-semibold">
                        Evidence upload & AI extraction unavailable on backend
                      </p>
                      <p className="mt-0.5 leading-relaxed">
                        <code className="font-mono">
                          POST /api/v1/verify/cases/{"{id}"}/evidence
                        </code>{" "}
                        and{" "}
                        <code className="font-mono">
                          POST /api/v1/verify/cases/{"{id}"}/analyze
                        </code>{" "}
                        are not yet implemented. You can validate a file
                        locally here, and submit the payment reference for
                        server-side verification.
                      </p>
                    </div>
                  </div>

                  <EvidenceDropzone
                    file={selectedFile}
                    onFileChange={setSelectedFile}
                    disabled={isRunning}
                  />

                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setStage(1)}
                      disabled={isRunning}
                    >
                      <ArrowLeft className="h-4 w-4" />
                      Back
                    </Button>
                    <div className="flex items-center gap-2.5">
                      <Button
                        type="button"
                        variant="secondary"
                        disabled
                        title="Backend evidence upload endpoint is not implemented yet"
                      >
                        Upload & verify (unavailable)
                      </Button>
                      <Button
                        type="button"
                        disabled={isRunning}
                        onClick={() => void handleSubmitVerification()}
                      >
                        Submit verification
                        <ArrowRight className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ) : null}

            {stage === 3 ? (
              <div className="space-y-4">
                <ProcessingPanel
                  steps={steps}
                  error={processingError}
                  retrying={isRunning}
                  onRetry={() => void handleSubmitVerification()}
                />
                {processingError ? (
                  <div className="flex justify-start">
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setStage(1)}
                    >
                      <ArrowLeft className="h-4 w-4" />
                      Edit case details
                    </Button>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>

          <aside className="lg:col-span-4">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Verification summary</CardTitle>
                <Badge tone="teal">Backend API</Badge>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <dl className="divide-y divide-slate-100">
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Order ID</dt>
                    <dd className="font-mono font-medium text-slate-900">
                      {watchedOrder || "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Payment ref / UTR</dt>
                    <dd className="font-mono text-slate-900">
                      {watchedRef || "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Amount</dt>
                    <dd className="font-mono font-semibold tabular-nums text-slate-900">
                      {parsedPaise !== null ? formatPaiseToInr(parsedPaise) : "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Attachment</dt>
                    <dd className="truncate font-mono text-slate-700">
                      {selectedFile ? selectedFile.name : "None"}
                    </dd>
                  </div>
                </dl>

                <div className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-slate-600">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                  <p className="leading-relaxed">
                    Uploaded screenshots are supporting evidence only. Only the
                    backend provider lookup can issue{" "}
                    <code className="font-mono">VERIFIED</code>.
                  </p>
                </div>
              </CardContent>
            </Card>
          </aside>
        </div>
      )}
    </div>
  );
}
