import { NextResponse } from "next/server";
import { AUTH_COOKIE_NAME } from "@/lib/auth/constants";
import type { LoginResponse } from "@/types/auth";

const BACKEND_URL = process.env.BACKEND_API_URL || "http://localhost:8000";

export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { type: "about:blank", title: "Bad request", status: 400, detail: "Invalid JSON body" },
      { status: 400 }
    );
  }

  if (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_AUTH_MODE === "mock") {
    const parsed = body as { username?: string; password?: string };
    if (!parsed.username?.trim() || !parsed.password) {
      return NextResponse.json(
        {
          type: "about:blank",
          title: "Authentication failed",
          status: 401,
          detail: "Username and password are required",
        },
        { status: 401 }
      );
    }

    const res = NextResponse.json(
      {
        user: {
          id: "usr_dev_01",
          username: parsed.username.trim(),
          role: "merchant",
          merchant_id: "m_dev_849201",
          is_active: true,
          created_at: new Date().toISOString(),
        },
      },
      { status: 200 }
    );
    const isHttps =
      request.url.startsWith("https://") ||
      request.headers.get("x-forwarded-proto") === "https";

    res.cookies.set(AUTH_COOKIE_NAME, "mock-dev-session-token", {
      httpOnly: true,
      sameSite: "lax",
      secure: isHttps,
      path: "/",
      maxAge: 1800,
    });
    return res;
  }

  try {
    const upstream = await fetch(`${BACKEND_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    const data = await upstream.json().catch(() => null);

    if (!upstream.ok) {
      return NextResponse.json(
        data || {
          type: "about:blank",
          title: "Authentication failed",
          status: upstream.status,
          detail: "Invalid username or password",
        },
        { status: upstream.status }
      );
    }

    const loginData = data as LoginResponse;
    const response = NextResponse.json(
      { user: loginData.user },
      { status: 200 }
    );

    const isHttps =
      request.url.startsWith("https://") ||
      request.headers.get("x-forwarded-proto") === "https";

    response.cookies.set(AUTH_COOKIE_NAME, loginData.access_token, {
      httpOnly: true,
      sameSite: "lax",
      secure: isHttps,
      path: "/",
      maxAge: 1800,
    });

    return response;
  } catch {
    return NextResponse.json(
      {
        type: "about:blank",
        title: "Backend unreachable",
        status: 503,
        detail: "Authentication service is currently unavailable.",
      },
      { status: 503 }
    );
  }
}
