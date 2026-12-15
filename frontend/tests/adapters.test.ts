import { afterEach, describe, expect, it, vi } from "vitest";
import { BackendVerifyAdapter } from "@/lib/api/backend-verify-adapter";
import { parseErrorResponse } from "@/lib/api/http";

const rawCase = {
  case_id: "case_1", merchant_id: "merchant_1", order_id: "order_1",
  amount_paise: 1000, state: "PENDING", created_at: "2026-12-15T00:00:00Z",
  updated_at: "2026-12-15T00:00:00Z", version: 0, is_simulated: true,
};
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
afterEach(() => vi.unstubAllGlobals());

describe("Backend Verify contract", () => {
  it("creates a case with a stable caller key and no client tenant field", async () => {
    const fetch = vi.fn().mockResolvedValue(json(rawCase));
    vi.stubGlobal("fetch", fetch);
    const result = await new BackendVerifyAdapter().createCase({
      order_id: "order_1", amount_paise: 1000, idempotency_key: "stable-key-123456789",
    });
    const [path, init] = fetch.mock.calls[0]!;
    expect(path).toBe("/api/verify");
    expect(init.headers["Idempotency-Key"]).toBe("stable-key-123456789");
    expect(JSON.parse(init.body)).toEqual({ order_id: "order_1", amount_paise: 1000 });
    expect(result.is_simulated).toBe(true);
  });

  it("uploads multipart evidence and analyzes with POST", async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(json({ evidence_id: "ev_1", storage_id: "opaque",
        case_id: "case_1", sha256: "abc", content_type: "image/png", byte_size: 1,
        created_at: rawCase.created_at }))
      .mockResolvedValueOnce(json({ case: rawCase, metadata: { extraction_status: "NOT_CONFIGURED" },
        candidate_claims: null }));
    vi.stubGlobal("fetch", fetch);
    const adapter = new BackendVerifyAdapter();
    const evidence = await adapter.uploadEvidence("case_1", new File(["x"], "a.png", { type: "image/png" }));
    expect(fetch.mock.calls[0]![1].body).toBeInstanceOf(FormData);
    expect(fetch.mock.calls[0]![1].headers["Content-Type"]).toBeUndefined();
    const result = await adapter.analyzeCase("case_1", evidence.evidence_id, "analysis-key-123456");
    expect(fetch.mock.calls[1]![0]).toBe("/api/verify/case_1/analyze");
    expect(fetch.mock.calls[1]![1].method).toBe("POST");
    expect(JSON.parse(fetch.mock.calls[1]![1].body)).toEqual({ evidence_id: "ev_1" });
    expect(result.extraction_status).toBe("NOT_CONFIGURED");
    expect(result.case_data.state).toBe("PENDING");
  });

  it("lists cases and returns saved audit events", async () => {
    const fetch = vi.fn().mockResolvedValueOnce(json({ items: [rawCase] }))
      .mockResolvedValueOnce(json(rawCase)).mockResolvedValueOnce(json({ items: [{ id: "audit_1" }] }));
    vi.stubGlobal("fetch", fetch);
    const adapter = new BackendVerifyAdapter();
    expect((await adapter.listCases())[0]?.verification_id).toBe("case_1");
    expect((await adapter.getCase("case_1")).audit_events?.[0]?.id).toBe("audit_1");
  });

  it("surfaces backend errors without mock fallback", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Provider unavailable" }, 503)));
    await expect(new BackendVerifyAdapter().listCases()).rejects.toMatchObject({ status: 503 });
  });

  it("handles both problem details and FastAPI validation errors", async () => {
    expect((await parseErrorResponse(json({ detail: "Invalid key" }, 400))).detail).toBe("Invalid key");
    expect((await parseErrorResponse(json({ detail: [{ msg: "Invalid amount" }] }, 422))).detail)
      .toBe("Request validation failed");
  });
});
