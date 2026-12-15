import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { AUTH_COOKIE_NAME } from "@/lib/auth/constants";

const BACKEND_URL = process.env.BACKEND_API_URL || "http://localhost:8000";

export async function GET(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json(
      { type: "about:blank", title: "Unauthorized", status: 401, detail: "Not authenticated" },
      { status: 401 }
    );
  }

  const url = new URL(request.url);
  const limit = url.searchParams.get("limit") || "50";
  const offset = url.searchParams.get("offset") || "0";

  try {
    const upstream = await fetch(
      `${BACKEND_URL}/notifications?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`,
      {
        method: "GET",
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      }
    );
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
        detail: "Notification service is currently unavailable.",
      },
      { status: 503 }
    );
  }
}
