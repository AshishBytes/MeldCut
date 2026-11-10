export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path.startsWith("/api") ? path : `/api${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let detail: unknown = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      detail = data.detail ?? data;
    } catch {
      // Keep the compact HTTP fallback above.
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function jsonBody(value: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(value) };
}

export async function downloadPost(path: string, filenameHint: string): Promise<void> {
  const response = await fetch(path, { method: "POST" });
  if (!response.ok) throw new ApiError(response.status, await response.text());
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filenameHint;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function readableError(error: unknown): string {
  if (error instanceof ApiError) {
    if (typeof error.detail === "string") return error.detail;
    const detail = error.detail as { message?: string; checks?: Array<{ detail: string }> };
    return detail?.message || detail?.checks?.map((check) => check.detail).join(" · ") || error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong";
}
