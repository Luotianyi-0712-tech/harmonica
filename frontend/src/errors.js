/** Shared API error shape (contracts.md §8). */

export class ApiError extends Error {
  constructor({
    code = 'ERR_INTERNAL', message = '请求失败', detail = '', retryable = false,
    stage = '', request_id = '', status = 0,
  } = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.detail = detail
    this.retryable = retryable
    this.stage = stage
    this.request_id = request_id
    this.status = status
  }
}

export function apiErrorFrom(payload, status = 0) {
  const body = payload && typeof payload === 'object' ? payload : {}
  const err = body.error && typeof body.error === 'object' ? body.error : body
  return new ApiError({
    code: err.code || (status === 404 ? 'ERR_NOT_FOUND' : 'ERR_INTERNAL'),
    message: err.message || body.message || `请求失败（${status || '网络'}）`,
    detail: err.detail || (typeof body.detail === 'string' ? body.detail : ''),
    retryable: Boolean(err.retryable),
    stage: err.stage || '',
    request_id: err.request_id || body.request_id || '',
    status,
  })
}

export function errorMessage(payload, fallback = '请求失败') {
  if (payload instanceof Error) return payload.message || fallback
  if (payload && typeof payload === 'object') {
    if (payload.message) return payload.message
    if (payload.error && payload.error.message) return payload.error.message
    if (typeof payload.detail === 'string' && payload.detail) return payload.detail
  }
  return fallback
}

export function isAbort(err) {
  return Boolean(err) && (err.name === 'AbortError' || err.code === 'ABORT_ERR')
}
