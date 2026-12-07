export class ApiError extends Error {
  constructor(readonly status: number, readonly retryAfter: string | null) {
    super(`Request failed (${status}).`)
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) throw new ApiError(response.status, response.headers.get('Retry-After'))
  return response.json() as Promise<T>
}

export function post<T>(path: string, data: object): Promise<T> {
  return api<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })
}
