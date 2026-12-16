"use client";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api/http";
import { ApiError } from "@/types/error";
import type { DataMode, Grievance, WorkflowEvent } from "@/types/protection";

const field = "w-full rounded-lg border border-slate-300 bg-white p-3 text-sm";
const labels: Record<string, string> = {
  add_information: "Add supporting information",
  request_information: "Request more information", escalate: "Escalate for review",
  propose: "Propose a resolution", approve: "Approve proposal", reject: "Reject proposal",
  resolve: "Record manual resolution", close: "Close case",
};

export default function ResolvePage() {
  const [reference, setReference] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [customer, setCustomer] = React.useState("");
  const [mode, setMode] = React.useState<DataMode>("actual");
  const [consent, setConsent] = React.useState(false);
  const [mockEnabled, setMockEnabled] = React.useState(false);
  const [items, setItems] = React.useState<Grievance[]>([]);
  const [selected, setSelected] = React.useState<Grievance | null>(null);
  const [history, setHistory] = React.useState<WorkflowEvent[]>([]);
  const [page, setPage] = React.useState(0);
  const [historyPage, setHistoryPage] = React.useState(0);
  const [action, setAction] = React.useState("");
  const [reason, setReason] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const retry = React.useRef<{ payload: string; path: string; key: string } | null>(null);
  const load = React.useCallback(async () => {
    const data = await apiFetch<{ items: Grievance[] }>(`/api/resolve/cases?limit=20&offset=${page * 20}`);
    setItems(data.items);
  }, [page]);
  React.useEffect(() => {
    void load().catch(() => setError("Could not load grievances."));
    void apiFetch<{ mock_enabled: boolean }>("/api/resolve/config")
      .then(data => setMockEnabled(data.mock_enabled)).catch(() => {});
  }, [load]);
  const selectedId = selected?.case_id;
  const selectedVersion = selected?.version;
  React.useEffect(() => {
    let cancelled = false;
    if (selectedId) {
      void apiFetch<{ items: WorkflowEvent[] }>(`/api/resolve/cases/${selectedId}/history?limit=50&offset=${historyPage * 50}`)
        .then(data => { if (!cancelled) setHistory(data.items); })
        .catch(() => { if (!cancelled) setError("Could not load case history."); });
    }
    return () => { cancelled = true; };
  }, [selectedId, selectedVersion, historyPage]);

  async function submit(path: string, body: object) {
    setBusy(true); setError(null);
    try {
      const payload = JSON.stringify(body);
      if (retry.current?.path !== path || retry.current?.payload !== payload)
        retry.current = { path, payload, key: crypto.randomUUID() };
      const result = await apiFetch<Grievance>(path, {
        method: "POST", body: payload, headers: { "Idempotency-Key": retry.current.key },
      });
      retry.current = null;
      setSelected(result); setAction(""); setReason(""); setHistoryPage(0);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail || err.title : "Could not save this operation.");
    } finally { setBusy(false); }
  }
  async function selectCase(id: string) {
    setBusy(true); setError(null);
    try {
      setSelected(await apiFetch<Grievance>(`/api/resolve/cases/${id}`));
      setAction(""); setReason(""); setHistory([]); setHistoryPage(0);
    } catch { setError("Could not retrieve the grievance."); }
    finally { setBusy(false); }
  }

  return <div className="space-y-6">
    <div><h1 className="text-xl font-semibold">Rakshak Resolve</h1>
      <p className="text-sm text-slate-600">Submit payment grievances and track human review.</p></div>
    {error && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-sm">{error}</p>}
    <div className="grid gap-6 lg:grid-cols-2">
      <Card><CardHeader><CardTitle>New grievance</CardTitle></CardHeader><CardContent>
        <form className="space-y-4" onSubmit={e => { e.preventDefault(); void submit("/api/resolve/cases", {
          complaint_text: description, customer_reference: customer, transaction_reference: reference.trim() || null,
          consent, data_mode: mode,
        }); }}>
          {mockEnabled && <label className="block text-sm">Data mode<select aria-label="Data mode" className={field}
            value={mode} disabled={busy} onChange={e => setMode(e.target.value as DataMode)}>
            <option value="actual">Actual data</option><option value="mock">Mock data</option></select></label>}
          <label className="block text-sm" htmlFor="reference">Verification ID or order reference (optional)</label>
          <Input id="reference" value={reference} maxLength={255} disabled={busy} onChange={e => setReference(e.target.value)} />
          <label className="block text-sm" htmlFor="customer">Customer reference (optional)</label>
          <Input id="customer" value={customer} maxLength={128} disabled={busy} onChange={e => setCustomer(e.target.value)} />
          <label className="block text-sm" htmlFor="complaint">Complaint description</label>
          <textarea id="complaint" className={field} rows={5} required minLength={5} maxLength={8000}
            disabled={busy} value={description} onChange={e => setDescription(e.target.value)} />
          <label className="flex gap-2 text-sm"><input type="checkbox" required checked={consent}
            disabled={busy} onChange={e => setConsent(e.target.checked)} />I have permission to submit and store this complaint.</label>
          <div className="flex gap-2"><Button disabled={busy || !consent || description.trim().length < 5} type="submit">
            {busy ? "Saving..." : "Submit grievance"}</Button>
            {mockEnabled && <Button type="button" variant="secondary" disabled={busy} onClick={() => {
              setMode("mock"); setDescription("My refund has not been received after the order was cancelled.");
              setReference(""); setCustomer("Sample customer");
            }}>Load mock example</Button>}</div>
        </form>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Case review</CardTitle></CardHeader><CardContent className="space-y-4">
        {selected ? <>
          <div className="flex flex-wrap gap-2"><Badge tone="neutral">{selected.state.replaceAll("_", " ")}</Badge>
            <Badge tone={selected.is_simulated ? "amber" : "neutral"}>{selected.is_simulated ? "Mock data" : "Actual data"}</Badge></div>
          <p className="break-all font-mono text-xs">{selected.case_id}</p>
          <p className="text-sm font-medium">{selected.category.replaceAll("_", " ")}</p>
          <p className="whitespace-pre-wrap text-sm">{selected.complaint_text}</p>
          {selected.verification_id && <p className="text-sm">Linked Verify state · {selected.verification_state}</p>}
          <p className="text-xs text-slate-500">{selected.policy.explanation}</p>
          {selected.proposal && <p className="rounded bg-slate-50 p-3 text-sm">Proposal · {selected.proposal}</p>}
          {selected.resolution && <p className="rounded bg-emerald-50 p-3 text-sm">Recorded resolution · {selected.resolution}</p>}
          {selected.available_actions.length > 0 && <form className="space-y-3" onSubmit={e => {
            e.preventDefault(); void submit(`/api/resolve/cases/${selected.case_id}/actions`,
              { action, reason, expected_version: selected.version });
          }}>
            <label className="block text-sm">Review action<select aria-label="Review action" className={field}
              required value={action} disabled={busy} onChange={e => setAction(e.target.value)}>
              <option value="">Select action</option>
              {selected.available_actions.map(value => <option key={value} value={value}>{labels[value] || value}</option>)}
            </select></label>
            <label className="block text-sm" htmlFor="review-reason">Reason or resolution details</label>
            <textarea id="review-reason" className={field} rows={3} value={reason} required minLength={5}
              maxLength={2000} disabled={busy} onChange={e => setReason(e.target.value)} />
            <p className="text-xs text-slate-500">Actions record internal review decisions. Any refund execution requires the authorized provider process.</p>
            <Button disabled={busy || !action || reason.trim().length < 5} type="submit">Save review action</Button>
          </form>}
          {selected.state === "RESOLUTION_PROPOSED" && !selected.available_actions.includes("approve") &&
            <p className="text-sm text-amber-700">A different reviewer must approve or reject this proposal.</p>}
          <Button variant="secondary" disabled={busy} onClick={() => void selectCase(selected.case_id)}>Refresh case</Button>
        </> : <p className="text-sm text-slate-500">Submit a grievance or choose a saved case.</p>}
      </CardContent></Card>
    </div>
    {selected && <Card><CardHeader><CardTitle>Case history</CardTitle></CardHeader><CardContent className="space-y-3">
      {history.map(event => <div key={event.id} className="border-b pb-3 text-sm">
        <p className="font-medium">{event.action.replaceAll("_", " ")} · {event.new_state?.replaceAll("_", " ")}</p>
        <p>{event.details}</p><p className="text-xs text-slate-500">{new Date(event.created_at).toLocaleString()}</p>
      </div>)}
      <div className="flex gap-2"><Button variant="secondary" disabled={historyPage === 0} onClick={() => setHistoryPage(p => p - 1)}>Previous events</Button>
        <Button variant="secondary" disabled={history.length < 50} onClick={() => setHistoryPage(p => p + 1)}>Next events</Button></div>
    </CardContent></Card>}
    <Card><CardHeader><CardTitle>Saved grievances</CardTitle></CardHeader><CardContent className="space-y-3">
      {items.length === 0 && <p className="text-sm text-slate-500">No grievances on this page.</p>}
      {items.map(item => <button className="flex w-full flex-wrap justify-between gap-2 rounded border p-3 text-left text-sm"
        key={item.case_id} disabled={busy} onClick={() => void selectCase(item.case_id)}>
        <span>{item.category.replaceAll("_", " ")} · {item.state.replaceAll("_", " ")}</span>
        <span>{item.is_simulated ? "Mock" : "Actual"} · {new Date(item.created_at).toLocaleString()}</span>
      </button>)}
      <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(p => p - 1)}>Newer</Button>
        <Button variant="secondary" disabled={items.length < 20} onClick={() => setPage(p => p + 1)}>Older</Button>
        <Button variant="secondary" onClick={() => void load().catch(() => setError("Could not refresh cases."))}>Refresh</Button></div>
    </CardContent></Card>
  </div>;
}
