import { ApiError, type ProblemDetail } from "@/types/error";

export async function parseErrorResponse(res: Response): Promise<ApiError> {
  let body: Partial<ProblemDetail> | null = null;
  try {
    body = (await res.json()) as Partial<ProblemDetail>;
  } catch {
    body = null;
  }

  return new ApiError({
    type: body?.type || "about:blank",
    title: body?.title || res.statusText || "Request failed",
    status: body?.status || res.status,
    detail: typeof body?.detail === "string" ? body.detail : body?.detail ? "Request validation failed" : null,
    instance: body?.instance ?? null,
  });
}

export async function apiFetch<T>(
  input: RequestInfo | URL,
  init?: RequestInit & { onUnauthorized?: () => void }
): Promise<T> {
  const { onUnauthorized, headers, ...rest } = init || {};
  const res = await fetch(input, {
    ...rest,
    headers: {
      ...(rest.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...headers,
    },
  });

  if (!res.ok) {
    if (res.status === 401 && onUnauthorized) {
      onUnauthorized();
    }
    throw await parseErrorResponse(res);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}
