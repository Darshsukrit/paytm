import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { AUTH_COOKIE_NAME } from "@/lib/auth/constants";

const BACKEND_URL = process.env.BACKEND_API_URL || "http://localhost:8000";
const MAX_BODY = 10 * 1024 * 1024 + 65536;

export async function proxyBackend(request: Request, path: string) {
  const token = (await cookies()).get(AUTH_COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  if (request.method !== "GET") {
    const origin = request.headers.get("origin");
    const expectedOrigin = new URL(request.url);
    // Next.js may normalize request.url to its internal hostname.
    // Host is the browser-facing authority and cannot be set by browser scripts.
    const host = request.headers.get("host");
    if (host) expectedOrigin.host = host;
    const protocol = request.headers.get("x-forwarded-proto");
    if (protocol === "https" || protocol === "http") expectedOrigin.protocol = protocol + ":";
    if (origin && origin !== expectedOrigin.origin) {
      return NextResponse.json({ detail: "Invalid request origin" }, { status: 403 });
    }
  }
  const headers = new Headers({ Authorization: `Bearer ${token}` });
  for (const name of ["content-type", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  let body: ArrayBuffer | undefined;
  if (request.method !== "GET" && request.body) {
    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_BODY) {
        await reader.cancel();
        return NextResponse.json({ detail: "Evidence exceeds the 10 MiB limit" }, { status: 413 });
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
    body = bytes.buffer;
  }
  try {
    const upstream = await fetch(`${BACKEND_URL}${path}`, {
      method: request.method, headers, body, cache: "no-store",
      signal: AbortSignal.timeout(90_000),
    });
    const data = await upstream.json();
    return NextResponse.json(data, {
      status: upstream.status, headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      { detail: "Verification service is currently unavailable." }, { status: 503 },
    );
  }
}

export function proxyVerify(request: Request, path: string) {
  return proxyBackend(request, "/api/v1/verify/cases" + path);
}
