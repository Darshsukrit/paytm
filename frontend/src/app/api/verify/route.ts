import { proxyVerify } from "@/lib/api/verify-proxy";

export function POST(request: Request) { return proxyVerify(request, ""); }

export function GET(request: Request) {
  const query = new URL(request.url).searchParams;
  const params = new URLSearchParams();
  for (const key of ["limit", "offset"]) {
    const value = query.get(key);
    if (value !== null) params.set(key, value);
  }
  return proxyVerify(request, `?${params}`);
}
