// Typed API client generated from the FastAPI schema (Tech Stack §1).
// Regenerate after changing the API:  npm run api:types  (see README).
import createClient from 'openapi-fetch'

import { getSession, refreshSession } from '../auth/session'
import type { components, paths } from './schema'

export type Schemas = components['schemas']

/** RFC 9457 problem body the API returns for every error (System Design §2.3). */
export interface Problem {
  status: number
  code: string
  title: string
  detail?: string
  errors?: { loc: (string | number)[]; msg: string; type: string }[]
  /** The grid row (1-based) a receipt rule was broken on. */
  row?: number
  category_id?: number
}

export class ApiProblem extends Error {
  readonly status: number
  readonly code: string
  readonly problem: Problem

  constructor(problem: Problem) {
    super(problem.title)
    this.problem = problem
    this.status = problem.status
    this.code = problem.code
  }
}

// Endpoints that manage the session themselves: never retried after a refresh.
const SESSION_PATHS = ['/api/v1/auth/login', '/api/v1/auth/refresh', '/api/v1/auth/logout']

function withToken(request: Request): Request {
  const session = getSession()
  if (session) request.headers.set('Authorization', `Bearer ${session.accessToken}`)
  return request
}

/**
 * Adds the in-memory access token. When the API answers 401 (token expired or revoked),
 * gets a new token with the refresh cookie once and repeats the request.
 */
export async function authFetch(request: Request): Promise<Response> {
  const retry = request.clone()
  const response = await fetch(withToken(request))
  const path = new URL(request.url).pathname
  if (response.status !== 401 || !getSession() || SESSION_PATHS.includes(path)) return response
  const session = await refreshSession()
  return session ? fetch(withToken(retry)) : response
}

export const api = createClient<paths>({
  // Same origin as the SPA: Vite proxies /api in development, Nginx in production.
  baseUrl: globalThis.location?.origin ?? '',
  fetch: authFetch,
})

function toProblem(error: unknown, response: Response): ApiProblem {
  if (error && typeof error === 'object' && 'code' in error && typeof error.code === 'string') {
    return new ApiProblem({ ...(error as Problem), status: response.status })
  }
  // Not from the API itself: Nginx rate limit, proxy error, server down.
  const code = response.status === 429 ? 'RATE_LIMITED' : `HTTP_${response.status}`
  return new ApiProblem({ status: response.status, code, title: response.statusText })
}

interface Result {
  data?: unknown
  error?: unknown
  response: Response
}
/** The success branch's data type of an openapi-fetch result union. */
type DataOf<R> = R extends { data: infer D } ? D : never

/** Returns the response data, or throws ApiProblem (code NETWORK_ERROR when offline). */
export async function unwrap<R extends Result>(request: Promise<R>): Promise<DataOf<R>> {
  let result: R
  try {
    result = await request
  } catch {
    throw new ApiProblem({ status: 0, code: 'NETWORK_ERROR', title: 'Network error' })
  }
  if (result.error !== undefined || !result.response.ok) {
    throw toProblem(result.error, result.response)
  }
  return result.data as DataOf<R>
}
