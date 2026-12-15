import { proxyVerify } from "@/lib/api/verify-proxy";

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const query = new URL(request.url).searchParams;
  const params = new URLSearchParams();
  for (const key of ["limit", "offset"]) {
    const value = query.get(key);
    if (value !== null) params.set(key, value);
  }
  return proxyVerify(request, `/${encodeURIComponent(id)}/audit?${params}`);
}
