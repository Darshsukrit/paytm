import { proxyVerify } from "@/lib/api/verify-proxy";

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  return proxyVerify(request, `/${encodeURIComponent(id)}`);
}
