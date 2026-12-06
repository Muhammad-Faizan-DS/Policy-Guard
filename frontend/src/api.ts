export interface Provider { status: 'installed_unverified' | 'blocked' | 'degraded'; reason: string; installed_models: string[] }
export interface Readiness { status: 'ready' | 'degraded' | 'blocked'; database: string; worker: string; providers: Record<string, Provider>; model_inference_implemented: boolean; dev_jobs_enabled: boolean }
export interface Job { id: string; kind: string; state: string; payload: { steps: number; delay_ms: number }; progress: number; attempts: number; max_attempts: number; cancel_requested: boolean; result: { sum: number } | null; last_error: string | null }
export interface JobEvent { id: number; job_id: string; kind: string; data: Record<string, unknown>; created_at: number }
export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) { super(message) }
}

async function request<T>(path: string, options: RequestInit = {}, token = ''): Promise<T> {
  let response: Response
  try {
    response = await fetch('/api' + path, { ...options, headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Development-Token': token } : {}), ...options.headers } })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('network_error', 'Cannot reach the API. Check that it is running.', 0)
  }
  const body = await response.json().catch(() => null)
  // A migration-required health response still contains useful, actual readiness.
  if (path === '/health/ready' && body?.database && body?.providers) return body as T
  if (!response.ok) throw new ApiError(body?.error?.code ?? 'http_error', body?.error?.message ?? 'The API request failed.', response.status)
  if (!body) throw new ApiError('invalid_response', 'The API returned an unreadable response.', response.status)
  return body as T
}

export const api = {
  health: (signal: AbortSignal) => request<Readiness>('/health/ready', { signal }),
  job: (id: string, token: string, signal?: AbortSignal) => request<Job>(`/dev/jobs/${encodeURIComponent(id)}`, { signal }, token),
  submit: (token: string, key: string) => request<Job>('/dev/jobs', { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ steps: 12, delay_ms: 500 }) }, token),
  cancel: (id: string, token: string) => request<Job>(`/dev/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }, token),
}

export const terminal = (state: string) => ['completed', 'cancelled', 'failed'].includes(state)

/** Fetch streaming supports an auth header; EventSource would expose a query token. */
export async function watchJob(id: string, token: string, cursor: number, signal: AbortSignal, onEvent: (event: JobEvent) => void): Promise<void> {
  const response = await fetch(`/api/dev/jobs/${encodeURIComponent(id)}/events`, {
    headers: { 'X-Development-Token': token, 'Last-Event-ID': String(cursor) }, signal,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(body?.error?.code ?? 'stream_error', body?.error?.message ?? 'Event stream unavailable.', response.status)
  }
  if (!response.body) throw new ApiError('empty_stream', 'Event stream unavailable.', response.status)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (!signal.aborted) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, '\n')
      let boundary: number
      while ((boundary = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2)
        const data = frame.split('\n').filter(line => line.startsWith('data: ')).map(line => line.slice(6)).join('\n')
        if (data) onEvent(JSON.parse(data) as JobEvent)
      }
      if (done) return
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
