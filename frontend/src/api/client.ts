// Minimal fetch wrapper. Replaced by the openapi-fetch client generated from
// the FastAPI schema once the first real endpoints exist (Tech Stack §1).
export const API_BASE = '/api/v1'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { Accept: 'application/json', ...init?.headers },
  })
  if (!response.ok) throw new ApiError(response.status, response.statusText)
  return (await response.json()) as T
}
