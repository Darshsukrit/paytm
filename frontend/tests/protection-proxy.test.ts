import { afterEach, expect, it, vi } from "vitest";
import { proxyBackend } from "@/lib/api/verify-proxy";
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => ({ value: "test-jwt" }) }) }));
afterEach(() => vi.unstubAllGlobals());

it("accepts the browser Host when Next uses an internal hostname", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ analysis_id: "saved" }), { status: 201 }));
  vi.stubGlobal("fetch", fetch);
  const result = await proxyBackend(new Request("http://localhost:3000/api/shield/analyze", {
    method: "POST", headers: { host: "127.0.0.1:3000", origin: "http://127.0.0.1:3000", "content-type": "application/json" },
    body: "{}",
  }), "/api/v1/shield/analyze");
  expect(result.status).toBe(201);
  expect(fetch).toHaveBeenCalledOnce();
});

it("rejects cross-origin submissions before forwarding", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const result = await proxyBackend(new Request("http://localhost:3000/api/resolve/cases", {
    method: "POST", headers: { host: "127.0.0.1:3000", origin: "https://untrusted.example" }, body: "{}",
  }), "/api/v1/resolve/cases");
  expect(result.status).toBe(403);
  expect(fetch).not.toHaveBeenCalled();
});
