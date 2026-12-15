import { describe, expect, it, vi } from "vitest";
import { BackendVerifyAdapter } from "@/lib/api/backend-verify-adapter";
import { parseErrorResponse } from "@/lib/api/http";
import { getVerifyClient } from "@/lib/api/verify-client";
import { ApiError } from "@/types/error";

describe("BackendVerifyAdapter & API error handling", () => {
  it("getVerifyClient always returns BackendVerifyAdapter", () => {
    const client = getVerifyClient();
    expect(client.mode).toBe("backend");
    expect(client).toBeInstanceOf(BackendVerifyAdapter);
  });

  it("BackendVerifyAdapter does not fake missing endpoints", async () => {
    const adapter = new BackendVerifyAdapter();
    await expect(adapter.listCases()).rejects.toMatchObject({ status: 501 });
    await expect(
      adapter.uploadEvidence("ver_1", new File(["a"], "a.png", { type: "image/png" }))
    ).rejects.toBeInstanceOf(ApiError);
  });

  it("parseErrorResponse parses RFC 7807 ProblemDetail", async () => {
    const mockResponse = new Response(
      JSON.stringify({
        type: "about:blank",
        title: "Invalid idempotency key",
        status: 400,
        detail: "Idempotency-Key must be 16-64 chars",
      }),
      { status: 400, headers: { "Content-Type": "application/json" } }
    );

    const err = await parseErrorResponse(mockResponse);
    expect(err.status).toBe(400);
    expect(err.title).toBe("Invalid idempotency key");
    expect(err.detail).toBe("Idempotency-Key must be 16-64 chars");
  });

  it("BackendVerifyAdapter surfaces 503 API errors without falling back to mock data", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            type: "about:blank",
            title: "Service Unavailable",
            status: 503,
            detail: "Backend error",
          }),
          { status: 503 }
        )
      )
    );

    const adapter = new BackendVerifyAdapter();
    await expect(
      adapter.createCase({ order_id: "ORD_1", amount_paise: 5000 })
    ).rejects.toMatchObject({ status: 503 });

    vi.unstubAllGlobals();
  });
});
