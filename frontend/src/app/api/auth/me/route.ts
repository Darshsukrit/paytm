import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { AUTH_COOKIE_NAME } from "@/lib/auth/constants";

const BACKEND_URL = process.env.BACKEND_API_URL || "http://localhost:8000";

export async function GET() {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE_NAME)?.value;

  if (!token) {
    return NextResponse.json(
      {
        type: "about:blank",
        title: "Unauthorized",
        status: 401,
        detail: "Not authenticated",
      },
      { status: 401 }
    );
  }

  if (
    process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_AUTH_MODE === "mock" &&
    token === "mock-dev-session-token"
  ) {
    return NextResponse.json(
      {
        id: "usr_dev_01",
        username: "merchant_demo",
        role: "merchant",
        merchant_id: "m_dev_849201",
        is_active: true,
        created_at: "2026-12-15T00:00:00Z",
      },
      { status: 200 }
    );
  }

  try {
    const upstream = await fetch(`${BACKEND_URL}/auth/me`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });

    const data = await upstream.json().catch(() => null);
    if (!upstream.ok) {
      const res = NextResponse.json(
        data || {
          type: "about:blank",
          title: "Unauthorized",
          status: upstream.status,
          detail: "Session expired or invalid",
        },
        { status: upstream.status }
      );
      if (upstream.status === 401) {
        res.cookies.delete(AUTH_COOKIE_NAME);
      }
      return res;
    }

    return NextResponse.json(data, { status: 200 });
  } catch {
    return NextResponse.json(
      {
        type: "about:blank",
        title: "Backend unreachable",
        status: 503,
        detail: "Unable to verify session with backend.",
      },
      { status: 503 }
    );
  }
}
