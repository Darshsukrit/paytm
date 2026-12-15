"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ChevronRight, Plus, RefreshCw, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { VerificationStateBadge } from "@/features/verify/components/state-badge";
import { getVerifyClient } from "@/lib/api/verify-client";
import { formatPaiseToInr, formatUtcTimestamp } from "@/lib/utils/format";
import { ApiError } from "@/types/error";
import type { VerificationState } from "@/types/verify";

const ALL_STATES: Array<VerificationState | "ALL"> = [
  "ALL",
  "VERIFIED",
  "PENDING",
  "MISMATCH",
  "NOT_FOUND",
  "POSSIBLE_DUPLICATE",
  "UNVERIFIABLE",
  "PROVIDER_UNAVAILABLE",
];

const PAGE_SIZE = 10;

export default function CaseHistoryPage() {
  const router = useRouter();
  const client = React.useMemo(() => getVerifyClient(), []);
  const [search, setSearch] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState<VerificationState | "ALL">("ALL");
  const [page, setPage] = React.useState(1);
  const [directId, setDirectId] = React.useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["verify-cases"],
    queryFn: () => client.listCases(),
    retry: false,
  });

  const stateCounts = React.useMemo(() => {
    const map: Record<string, number> = { ALL: data?.length ?? 0 };
    for (const item of data || []) {
      map[item.state] = (map[item.state] || 0) + 1;
    }
    return map;
  }, [data]);

  const filtered = React.useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.filter((item) => {
      if (statusFilter !== "ALL" && item.state !== statusFilter) return false;
      if (!q) return true;
      return (
        item.order_id.toLowerCase().includes(q) ||
        item.verification_id.toLowerCase().includes(q) ||
        (item.payment_reference || "").toLowerCase().includes(q) ||
        (item.reason_code || "").toLowerCase().includes(q)
      );
    });
  }, [data, search, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const handleDirectLookup = (e: React.FormEvent) => {
    e.preventDefault();
    if (directId.trim()) {
      router.push(`/verify/${encodeURIComponent(directId.trim())}`);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Verification cases
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Payment verification cases scoped to your merchant account.
          </p>
        </div>

        <Link href="/verify/new">
          <Button>
            <Plus className="h-4 w-4" />
            New verification
          </Button>
        </Link>
      </div>

      <Card>
        <CardHeader className="space-y-3.5">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="relative flex-1 md:max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Filter loaded cases by order ID, UTR, case ID..."
                aria-label="Filter verification cases"
                className="pl-9"
              />
            </div>

            <form onSubmit={handleDirectLookup} className="flex gap-2">
              <Input
                value={directId}
                onChange={(e) => setDirectId(e.target.value)}
                placeholder="Lookup by verification_id..."
                aria-label="Lookup by verification ID"
                className="w-56 font-mono text-xs"
              />
              <Button type="submit" variant="secondary" size="md" disabled={!directId.trim()}>
                Open case
              </Button>
            </form>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {ALL_STATES.map((state) => {
              const count = stateCounts[state] ?? 0;
              return (
                <button
                  key={state}
                  type="button"
                  onClick={() => {
                    setStatusFilter(state);
                    setPage(1);
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-xs transition-colors ${
                    statusFilter === state
                      ? "border-[#0A1D33] bg-[#0A1D33] text-white"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <span>{state}</span>
                  <span
                    className={`rounded px-1 text-[10px] ${
                      statusFilter === state
                        ? "bg-white/15 text-white"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>
        </CardHeader>

        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-8 text-center text-sm text-slate-500">
              Loading verification cases...
            </div>
          ) : error ? (
            <div className="space-y-3 p-8 text-center">
              <AlertCircle className="mx-auto h-6 w-6 text-amber-600" />
              <div className="space-y-1">
                <p className="text-sm font-semibold text-slate-900">
                  {error instanceof ApiError && error.status === 501
                    ? "Case listing endpoint unavailable"
                    : "Unable to load verification cases"}
                </p>
                <p className="mx-auto max-w-md text-xs text-slate-600">
                  {error instanceof ApiError
                    ? error.detail || error.title
                    : "Backend request failed."}
                </p>
              </div>
              <div className="flex justify-center gap-2 pt-1">
                <Button variant="secondary" size="sm" onClick={() => void refetch()}>
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </Button>
                <Link href="/verify/new">
                  <Button size="sm">Create verification case</Button>
                </Link>
              </div>
            </div>
          ) : paginated.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No verification cases found for this merchant.
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50/80 text-xs text-slate-500">
                    <tr>
                      <th className="px-5 py-3 font-medium">Order / Case ID</th>
                      <th className="px-5 py-3 font-medium">Amount</th>
                      <th className="px-5 py-3 font-medium">Status</th>
                      <th className="px-5 py-3 font-medium">Reason code</th>
                      <th className="px-5 py-3 font-medium">Updated</th>
                      <th className="px-5 py-3 text-right font-medium">Detail</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {paginated.map((item) => (
                      <tr key={item.verification_id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5">
                          <Link
                            href={`/verify/${item.verification_id}`}
                            className="font-mono text-xs font-semibold text-slate-900 hover:text-[#0066FF]"
                          >
                            {item.order_id}
                          </Link>
                          <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                            {item.verification_id}
                          </p>
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs font-medium tabular-nums text-slate-900">
                          {formatPaiseToInr(item.amount_paise)}
                        </td>
                        <td className="px-5 py-3.5">
                          <VerificationStateBadge state={item.state} />
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs text-slate-700">
                          {item.reason_code || "—"}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs text-slate-500">
                          {formatUtcTimestamp(item.updated_at)}
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <Link
                            href={`/verify/${item.verification_id}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-[#0066FF] hover:underline"
                          >
                            Inspect
                            <ChevronRight className="h-3.5 w-3.5" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-600">
                <span>
                  Page {page} of {totalPages} ({filtered.length} cases)
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
