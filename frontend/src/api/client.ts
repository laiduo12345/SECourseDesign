export interface ApiErrorBody {
  code?: string
  message?: string
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: ApiErrorBody | null,
  ) {
    super(body?.message ?? `请求失败（${status}）`)
  }
}

let csrfToken: string | null = null

export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

export function getCsrfToken(): string | null {
  return csrfToken
}

// 与 Discussion.vue 的 request prop 同签名，便于把同一客户端传给子组件。
export type ApiRequest = <T>(path: string, options?: RequestInit) => Promise<T>

/**
 * 统一 API 客户端：同源 /api/v1，自动携带会话 cookie（df_session）与 CSRF 头。
 * 写请求的 Idempotency-Key 由调用方通过 options.headers 显式传入。
 */
export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (csrfToken) headers.set('X-CSRF-Token', csrfToken)
  const res = await fetch(`/api/v1${path}`, {
    ...options,
    headers,
    credentials: 'include',
  })
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, body)
  return body as T
}
