import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { AUTH_COOKIE_NAME } from "@/lib/auth/constants";

const BACKEND_URL = process.env.BACKEND_API_URL || "http://localhost:8000";

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json(
      { type: "about:blank", title: "Unauthorized", status: 401, detail: "Not authenticated" },
      { status: 401 }
    );
  }

  const body = await request.json().catch(() => null);
  const idempotencyKey = request.headers.get("Idempotency-Key");

  try {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    };
    if (idempotencyKey) {
      headers["Idempotency-Key"] = idempotencyKey;
    }

    const upstream = await fetch(`${BACKEND_URL}/v1/verify`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
    const data = await upstream.json().catch(() => null);
    return NextResponse.json(
      data || { type: "about:blank", title: upstream.statusText, status: upstream.status },
      { status: upstream.status }
    );
  } catch {
    return NextResponse.json(
      {
        type: "about:blank",
        title: "Backend unreachable",
        status: 503,
        detail: "Verification service is currently unavailable.",
      },
      { status: 503 }
    );
  }
}
