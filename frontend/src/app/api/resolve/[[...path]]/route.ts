import { proxyBackend } from "@/lib/api/verify-proxy";
type Context = { params: Promise<{ path?: string[] }> };
async function handle(request: Request, context: Context) {
  const { path = [] } = await context.params;
  const suffix = path.map(encodeURIComponent).join("/");
  return proxyBackend(request, "/api/v1/resolve" + (suffix ? "/" + suffix : "") + new URL(request.url).search);
}
export const GET = handle;
export const POST = handle;
