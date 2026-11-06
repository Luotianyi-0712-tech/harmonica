/** The single HTTP client for the UI.
 *
 * - Every network call (API, sample manifest, sample audio) goes through here.
 * - All errors normalize to ApiError (contracts.md §8).
 * - M4 is not deployed yet, so `auto` mode falls back to deterministic mocks
 *   on a network failure / 404 / 503. The payload keeps `mock: true` and the
 *   workbench shows a "演示数据" badge. `setApiMode('live'|'mock'|'auto')`
 *   lets tests and manual checks pin the behaviour.
 */
import { ApiError, apiErrorFrom, errorMessage, isAbort } from './errors.js'
import {
  mockCancelJob, mockExport, mockGetJob, mockHealth, mockImport,
  mockImportLibrary, mockInterchange, mockRender, mockSearchLibrary,
  mockStartJob,
} from './mock/handlers.js'

const KEY_TO_MIDI = {
  C: 60, Db: 61, D: 62, Eb: 63, E: 64, F: 65, 'F#': 66,
  G: 67, Ab: 68, A: 69, Bb: 70, B: 71,
}

/** Map the UI's target object to the frozen M4 Options field names. The UI
 *  keeps `harp_key`/`position`; the API still uses `apply_key_adaptation` and
 *  `harp_key_midi`. Extra keys are harmless and let mock mode keep its shape. */
export function normalizeOptions(options = {}) {
  const source = options && typeof options === 'object' ? options : {}
  const out = { ...source }
  const key = out.harp_key
  if (key && key !== 'C' && !out.apply_key_adaptation) out.apply_key_adaptation = key
  if (key && KEY_TO_MIDI[key] != null) out.harp_key_midi = KEY_TO_MIDI[key]
  return out
}

const DEFAULT_TIMEOUT = 20000
const envMode = (import.meta && import.meta.env && import.meta.env.VITE_API_MODE) || 'auto'
let mode = ['auto', 'live', 'mock'].includes(envMode) ? envMode : 'auto'
let mockReason = ''

export function setApiMode(next) {
  if (['auto', 'live', 'mock'].includes(next)) mode = next
  return mode
}

export function getApiMode() {
  return mode
}

export function getMockReason() {
  return mockReason
}

function markMock(reason) {
  mockReason = reason || '后端 API 未就绪'
  return mockReason
}

function buildQuery(params = {}) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value != null && value !== '' && value !== 'all') query.set(key, String(value))
  })
  const text = query.toString()
  return text ? `?${text}` : ''
}

function filenameFrom(headers, fallback) {
  const raw = headers && headers.get ? headers.get('content-disposition') : ''
  if (!raw) return fallback
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(raw)
  if (encoded) {
    try { return decodeURIComponent(encoded[1]) } catch (_) { return fallback }
  }
  const plain = /filename="?([^";]+)"?/i.exec(raw)
  return plain ? plain[1] : fallback
}

async function readPayload(res) {
  const text = await res.text().catch(() => '')
  if (!text) return {}
  try { return JSON.parse(text) } catch (_) { return { message: text.slice(0, 300) } }
}

async function request(path, {
  method = 'GET', body = null, headers = null, signal = null,
  responseType = 'json', mock = null, timeout = DEFAULT_TIMEOUT,
} = {}) {
  if (mode === 'mock') {
    if (!mock) throw new ApiError({ code: 'ERR_INTERNAL', message: '该接口没有演示实现' })
    return mock()
  }

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  const onAbort = () => controller.abort()
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', onAbort, { once: true })
  }
  try {
    if (typeof fetch !== 'function') throw new TypeError('fetch unavailable')
    const res = await fetch(path, {
      method, body, headers: headers || undefined, signal: controller.signal,
    })
    if (!res.ok) {
      const payload = await readPayload(res)
      const fallbackable = [404, 501, 502, 503].includes(res.status)
      if (mock && mode === 'auto' && fallbackable) {
        markMock(`后端返回 ${res.status}，已切换到演示数据`)
        return mock()
      }
      throw apiErrorFrom(payload, res.status)
    }
    if (responseType === 'blob') {
      return {
        blob: await res.blob(),
        filename: filenameFrom(res.headers, 'download.bin'),
      }
    }
    if (res.status === 204) return {}
    return await res.json()
  } catch (err) {
    if (isAbort(err)) {
      if (signal && signal.aborted) throw err
      throw new ApiError({ code: 'ERR_TIMEOUT', message: '请求超时，请重试', retryable: true, status: 0 })
    }
    if (err instanceof ApiError) throw err
    if (mock && mode === 'auto') {
      markMock('无法连接后端，已切换到演示数据')
      return mock()
    }
    throw new ApiError({
      code: 'ERR_NETWORK', message: '无法连接服务器，请确认后端已启动',
      detail: errorMessage(err, ''), retryable: true, status: 0,
    })
  } finally {
    clearTimeout(timer)
    if (signal) signal.removeEventListener('abort', onAbort)
  }
}

export function buildImportForm({ file = null, text = null, fmt = 'auto', options = {}, source = null } = {}) {
  const form = new FormData()
  if (file) form.append('file', file, file.name || 'upload')
  if (text != null) form.append('text', String(text))
  form.append('fmt', fmt || 'auto')
  form.append('options', JSON.stringify(options || {}))
  if (source) form.append('source', JSON.stringify(source))
  return form
}

export async function importScore(input = {}, signal = null) {
  const options = normalizeOptions(input.options)
  const form = buildImportForm({ ...input, options })
  return request('/api/import', {
    method: 'POST', body: form, signal,
    mock: () => mockImport({ ...input, options }),
  })
}

export async function interchange(input = {}, signal = null) {
  const options = normalizeOptions(input.options || input.target)
  const body = { ...input, options, target: options }
  return request('/api/interchange', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
    mock: () => mockInterchange(body),
  })
}

export async function render(input = {}, signal = null) {
  const options = normalizeOptions(input.options)
  const body = { ...input, options }
  return request('/api/render', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
    mock: () => mockRender(body),
  })
}

export async function exportResult(input = {}, signal = null) {
  const fallbackName = `harp-tab.${input.format || 'txt'}`
  return request('/api/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      result_id: input.result_id, score: input.score || null,
      events: input.events || null,
      format: input.format, options: normalizeOptions(input.options),
    }),
    signal,
    responseType: 'blob',
    timeout: 60000,
    mock: () => mockExport(input),
  }).then((res) => ({ ...res, filename: res.filename || fallbackName }))
}

export async function searchLibrary(params = {}, signal = null) {
  return request(`/api/library/search${buildQuery(params)}`, {
    signal,
    mock: () => mockSearchLibrary(params),
  })
}

export async function importLibrary(id, options = {}, signal = null) {
  return request(`/api/library/pieces/${encodeURIComponent(id)}/convert`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ options: normalizeOptions(options) }),
    signal,
    mock: () => mockImportLibrary(id, options),
  })
}

export async function startJob(kind, payload = {}, signal = null) {
  return request(`/api/jobs/${kind}`, {
    method: 'POST', body: payload, signal,
    mock: () => mockStartJob(kind, payload),
  })
}

export async function getJob(id, signal = null) {
  return request(`/api/jobs/${encodeURIComponent(id)}`, {
    signal,
    mock: () => mockGetJob(id),
  })
}

export async function cancelJob(id, signal = null) {
  return request(`/api/jobs/${encodeURIComponent(id)}/cancel`, {
    method: 'POST', signal,
    mock: () => mockCancelJob(id),
  })
}

export async function health(signal = null) {
  return request('/api/health', { signal, mock: mockHealth })
}

/** Sample manifests/audio are assets, but they still go through this module
 *  so no component performs its own fetch (M5 "api.js 唯一 HTTP 客户端"). */
export async function loadSampleManifest(set) {
  try {
    const res = await fetch(`/samples/${encodeURIComponent(set)}/manifest.json`)
    if (!res.ok) return null
    return await res.json()
  } catch (_) {
    return null
  }
}

export async function loadSampleAudio(url) {
  try {
    const res = await fetch(url)
    if (!res.ok) return null
    return await res.arrayBuffer()
  } catch (_) {
    return null
  }
}

export function downloadBlob(blob, filename) {
  if (typeof document === 'undefined' || typeof URL === 'undefined') return false
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || 'download.bin'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return true
}

export const api = {
  importScore, interchange, render, exportResult, searchLibrary, importLibrary,
  startJob, getJob, cancelJob, health, loadSampleManifest, loadSampleAudio,
  downloadBlob,
}

export { ApiError, errorMessage }
