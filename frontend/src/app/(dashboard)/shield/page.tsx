"use client";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api/http";
import { ApiError } from "@/types/error";
import { inrToPaise } from "@/lib/validation/verify";
import type { DataMode, ShieldAnalysis } from "@/types/protection";

const field = "w-full rounded-lg border border-slate-300 bg-white p-3 text-sm";
const samples: Record<string, string> = {
  sms: "Urgent! Share your OTP immediately or face legal action. Send money to a new beneficiary.",
  qr_context: "upi://pay?pa=sample@bank&pn=Sample%20Shop&am=125.50&cu=INR",
  beneficiary: "Sample Shop",
  amount: "950.00",
};

export default function ShieldPage() {
  const [kind, setKind] = React.useState("sms");
  const [text, setText] = React.useState("");
  const [mode, setMode] = React.useState<DataMode>("actual");
  const [consent, setConsent] = React.useState(false);
  const [mockEnabled, setMockEnabled] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [items, setItems] = React.useState<ShieldAnalysis[]>([]);
  const [selected, setSelected] = React.useState<ShieldAnalysis | null>(null);
  const [page, setPage] = React.useState(0);
  const retry = React.useRef<{ payload: string; key: string } | null>(null);

  const load = React.useCallback(async () => {
    const result = await apiFetch<{ items: ShieldAnalysis[] }>(`/api/shield/analyses?limit=20&offset=${page * 20}`);
    setItems(result.items);
  }, [page]);
  React.useEffect(() => {
    void load().catch(() => setError("Could not load analysis history."));
    void apiFetch<{ mock_enabled: boolean }>("/api/shield/config")
      .then(data => setMockEnabled(data.mock_enabled)).catch(() => {});
  }, [load]);

  async function analyze(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (kind === "amount" && !/^\d+(\.\d{1,2})?$/.test(text.trim())) {
        throw new Error("Enter a positive INR amount with up to two decimal places.");
      }
      const payload = JSON.stringify({
        input_type: kind, text: kind === "amount" ? "" : text,
        amount_paise: kind === "amount" ? inrToPaise(text.trim()) : null,
        consent, data_mode: mode,
      });
      if (retry.current?.payload !== payload) retry.current = { payload, key: crypto.randomUUID() };
      const result = await apiFetch<ShieldAnalysis>("/api/shield/analyze", {
        method: "POST", body: payload, headers: { "Idempotency-Key": retry.current.key },
      });
      retry.current = null;
      setSelected(result);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail || err.title : err instanceof Error ? err.message : "Analysis failed.");
    } finally { setBusy(false); }
  }

  return <div className="space-y-6">
    <div><h1 className="text-xl font-semibold">Rakshak Shield</h1>
      <p className="text-sm text-slate-600">Inspect payment messages, QR payloads, beneficiaries, and amounts.</p></div>
    {error && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-sm">{error}</p>}
    <div className="grid gap-6 lg:grid-cols-2">
      <Card><CardHeader><CardTitle>Payment context</CardTitle></CardHeader><CardContent>
        <form onSubmit={analyze} className="space-y-4">
          <label className="block text-sm">Analysis type
            <select aria-label="Analysis type" className={field} value={kind} disabled={busy}
              onChange={e => { setKind(e.target.value); setText(""); }}>
              <option value="sms">Message</option><option value="qr_context">QR payload</option>
              <option value="beneficiary">Beneficiary history</option><option value="amount">Amount comparison</option>
            </select></label>
          {mockEnabled && <label className="block text-sm">Data mode
            <select aria-label="Data mode" className={field} value={mode} disabled={busy}
              onChange={e => setMode(e.target.value as DataMode)}>
              <option value="actual">Actual data</option><option value="mock">Mock data</option>
            </select></label>}
          <label className="block text-sm" htmlFor="shield-input">{kind === "amount" ? "Amount (INR)" : "Context to analyze"}</label>
          {kind === "amount" ? <Input id="shield-input" inputMode="decimal" value={text} required disabled={busy}
            onChange={e => setText(e.target.value)} /> :
            <textarea id="shield-input" className={field} rows={5} value={text} required maxLength={8000}
              disabled={busy} onChange={e => setText(e.target.value)} />}
          <label className="flex gap-2 text-sm"><input type="checkbox" required checked={consent}
            onChange={e => setConsent(e.target.checked)} disabled={busy} />
            I have permission to analyze and store this information.</label>
          <div className="flex gap-2">
            <Button disabled={busy || !text.trim() || !consent} type="submit">{busy ? "Analyzing..." : "Analyze"}</Button>
            {mockEnabled && <Button type="button" variant="secondary" disabled={busy}
              onClick={() => { setMode("mock"); setText(samples[kind] || ""); }}>Load mock example</Button>}
          </div>
        </form>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Advisory assessment</CardTitle></CardHeader><CardContent className="space-y-4">
        {selected ? <>
          <div className="flex gap-2"><Badge tone={selected.risk_level === "HIGH" ? "amber" : "neutral"}>
            {selected.risk_level.replaceAll("_", " ")}</Badge>
            <Badge tone={selected.is_simulated ? "amber" : "neutral"}>{selected.is_simulated ? "Mock data" : "Actual data"}</Badge></div>
          <p className="text-sm">{selected.explanation}</p>
          {selected.indicators.length > 0 && <ul className="list-disc pl-5 text-sm">
            {selected.indicators.map((indicator, index) => <li key={index}>{indicator.indicator.replaceAll("_", " ")}</li>)}
          </ul>}
          <dl className="space-y-2 text-sm">{Object.entries(selected.details).map(([key, value]) =>
            <div key={key}><dt className="text-slate-500">{key.replaceAll("_", " ")}</dt>
              <dd className="break-all">{String(value ?? "Unavailable")}</dd></div>)}</dl>
          <p className="text-xs text-slate-500">Advisory indicators require independent review. Payment confirmation comes from Verify.</p>
          <p className="text-xs text-slate-500">Rules {selected.rule_version} · {new Date(selected.created_at).toLocaleString()}</p>
        </> : <p className="text-sm text-slate-500">Submit context or select a saved analysis.</p>}
      </CardContent></Card>
    </div>
    <Card><CardHeader><CardTitle>Saved analyses</CardTitle></CardHeader><CardContent className="space-y-3">
      {items.length === 0 && <p className="text-sm text-slate-500">No analyses on this page.</p>}
      {items.map(item => <button key={item.analysis_id} onClick={() => setSelected(item)}
        className="flex w-full flex-wrap justify-between gap-2 rounded border p-3 text-left text-sm">
        <span>{item.input_type.replaceAll("_", " ")} · {item.risk_level.replaceAll("_", " ")}</span>
        <span>{item.is_simulated ? "Mock" : "Actual"} · {new Date(item.created_at).toLocaleString()}</span>
      </button>)}
      <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(p => p - 1)}>Newer</Button>
        <Button variant="secondary" disabled={items.length < 20} onClick={() => setPage(p => p + 1)}>Older</Button>
        <Button variant="secondary" onClick={() => void load().catch(() => setError("Could not refresh analyses."))}>Refresh</Button></div>
    </CardContent></Card>
  </div>;
}
