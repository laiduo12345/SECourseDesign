import type { components } from './schema'

export type Schema = components['schemas']
export type ApiRequest = <T>(path: string, options?: RequestInit) => Promise<T>

export class ApiError extends Error {
  constructor(public status: number, public body: Schema['Error'] | null) {
    super(body?.message || '请求失败（' + status + '）')
  }
}

let csrfToken: string | null = null
let writesPaused = false
let invalid: (expired: boolean) => void = () => {}

export function setCsrfToken(token: string | null, paused = false) {
  csrfToken = token
  writesPaused = paused
}
export function getCsrfToken() { return csrfToken }
export function onSessionInvalid(handler: typeof invalid) { invalid = handler }

// Timeouts and server failures may arrive after a successful commit.
export function isWriteRejected(e: unknown) {
  return e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 408
}

export function explain(e: unknown) {
  return e instanceof ApiError ? e.message : '无法连接服务器，请稍后重试。'
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  const token = csrfToken
  const writing = !['GET', 'HEAD'].includes((options.method || 'GET').toUpperCase())
  if (writing && writesPaused) throw new Error('请先恢复会话。')
  if (writing && token) headers.set('X-CSRF-Token', token)
  if (typeof options.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch('/api/v1' + path, { ...options, headers, credentials: 'same-origin' })
  if (response.status === 204) return undefined as T
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    // Late errors from a previous account must not invalidate the current one.
    if (token && token === csrfToken && body?.code !== 'INVALID_CREDENTIALS') {
      if (response.status === 401) invalid(true)
      else if (writing && response.status === 403) invalid(false)
    }
    throw new ApiError(response.status, body)
  }
  if (body === null) throw new ApiError(response.status, {code: 'BAD_RESPONSE', message: '服务器响应不完整，请重试。'})
  return body as T
}

// Reuse the same key on an unconfirmed retry of the same write intent.
export function writeOptions(method: 'POST' | 'PUT' | 'DELETE', data: unknown, key: string): RequestInit {
  return { method, headers: { 'Idempotency-Key': key }, body: JSON.stringify(data) }
}
