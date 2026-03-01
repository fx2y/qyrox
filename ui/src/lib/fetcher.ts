/**
 * Custom fetch client for Orval. Reads base URL from env; falls back to localhost.
 */
const BASE = process.env["NEXT_PUBLIC_API_URL"] ?? "http://localhost:8000";

export async function fetchClient<T>(
  url: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(`${BASE}${url}`, options);
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new Error(`${response.status} ${response.statusText}: ${text}`);
  }
  return response.json() as Promise<T>;
}
