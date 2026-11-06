/** One conversion session shared by all three pages.
 *
 * Owns the request lifecycle: status/result/error/options/reviews, one
 * AbortController per request, a monotonically increasing requestId, and a
 * 300 ms debounce for target changes. A response is applied only when its id
 * is still the latest one, so a slow old request can never overwrite a newer
 * result (M5 §4.1).
 */
import { computed, getCurrentScope, onScopeDispose, ref } from 'vue'
import { api as defaultApi } from '../api.js'
import { isAbort } from '../errors.js'
import {
  allConfirmed, buildReviewItems, exportGate, pendingCount, reviewReducer,
} from '../review/store.js'
import { useOptions } from './useOptions.js'

function errorShape(err) {
  return {
    code: err?.code || 'ERR_INTERNAL',
    message: err?.message || '请求失败',
    detail: err?.detail || '',
    retryable: Boolean(err?.retryable),
    stage: err?.stage || '',
  }
}

export function useSession({
  api = defaultApi,
  options: optionsObject = null,
  debounceMs = 300,
  initialResult = null,
} = {}) {
  const target = optionsObject || useOptions().options
  const status = ref(initialResult ? 'ready' : 'idle')
  const result = ref(initialResult || null)
  const error = ref(null)
  const source = ref(initialResult?.input || null)
  const reviews = ref(buildReviewItems(initialResult))
  const requestId = ref(0)
  const loading = computed(() => status.value === 'loading')
  const gate = computed(() => exportGate(result.value, reviews.value))
  const canExport = computed(() => gate.value.canExport)
  const exportReason = computed(() => gate.value.reason)
  const pending = computed(() => pendingCount(reviews.value))
  const confirmed = computed(() => allConfirmed(reviews.value))

  let controller = null
  let debounceTimer = null
  let lastAction = null

  function clearDebounce() {
    if (debounceTimer) clearTimeout(debounceTimer)
    debounceTimer = null
  }

  function abortCurrent() {
    if (controller) {
      controller.abort()
      controller = null
    }
  }

  function begin() {
    abortCurrent()
    clearDebounce()
    const id = requestId.value + 1
    requestId.value = id
    controller = new AbortController()
    status.value = 'loading'
    error.value = null
    return { id, signal: controller.signal }
  }

  function isStale(id) {
    return id !== requestId.value
  }

  function settle(id, payload) {
    if (isStale(id)) return false
    result.value = payload
    source.value = payload?.input || source.value
    reviews.value = buildReviewItems(payload)
    status.value = 'ready'
    error.value = null
    controller = null
    return true
  }

  function fail(id, err, { keepResult = false } = {}) {
    if (isStale(id) || isAbort(err)) return false
    error.value = errorShape(err)
    status.value = 'error'
    if (!keepResult) {
      // Keep the previous result visible so the user can retry / switch back.
    }
    controller = null
    return true
  }

  async function importFile(file, fmt = 'auto') {
    if (!file) return false
    lastAction = { type: 'import', input: { file, fmt } }
    source.value = { kind: 'file', name: file.name || 'upload', fmt }
    const { id, signal } = begin()
    try {
      const payload = await api.importScore({
        file, text: null, fmt, options: { ...target }, signal,
      }, signal)
      return settle(id, payload)
    } catch (err) {
      fail(id, err)
      return false
    }
  }

  async function importText(text, fmt = 'auto') {
    if (!String(text || '').trim()) return false
    lastAction = { type: 'import', input: { text, fmt } }
    source.value = { kind: 'text', name: '粘贴文本', fmt }
    const { id, signal } = begin()
    try {
      const payload = await api.importScore({
        text, file: null, fmt, options: { ...target }, signal,
      }, signal)
      return settle(id, payload)
    } catch (err) {
      fail(id, err)
      return false
    }
  }

  async function importLibrary(id, { libraryApi = api } = {}) {
    lastAction = { type: 'library', input: { id } }
    source.value = { kind: 'library', name: id }
    const { id: request, signal } = begin()
    try {
      const payload = await libraryApi.importLibrary(id, { ...target }, signal)
      return settle(request, payload)
    } catch (err) {
      fail(request, err)
      return false
    }
  }

  async function interchangeText({ text, fmt = 'auto', source = null } = {}) {
    if (!String(text || '').trim()) return false
    lastAction = { type: 'interchange', input: { text, fmt, source } }
    const { id, signal } = begin()
    try {
      const payload = await api.interchange({
        text, fmt, source, target: { ...target }, options: { ...target },
      }, signal)
      return settle(id, payload)
    } catch (err) {
      fail(id, err)
      return false
    }
  }

  async function renderNow() {
    if (!result.value) return false
    const { id, signal } = begin()
    try {
      const payload = await api.render({
        result_id: result.value.result_id,
        score: result.value.score,
        options: { ...target },
      }, signal)
      return settle(id, payload)
    } catch (err) {
      fail(id, err, { keepResult: true })
      return false
    }
  }

  /** Debounced target change. Bumping requestId immediately invalidates any
   *  in-flight render, even before the debounce fires. */
  function setOptions(patch = {}, { immediate = false } = {}) {
    const keys = Object.keys(patch)
    if (!keys.length) return Promise.resolve(false)
    Object.assign(target, patch)
    if (!result.value) return Promise.resolve(false)
    requestId.value += 1
    abortCurrent()
    if (immediate) return renderNow()
    clearDebounce()
    debounceTimer = setTimeout(() => {
      debounceTimer = null
      renderNow()
    }, debounceMs)
    return Promise.resolve(true)
  }

  /** Correction editor: send a patched Score/events to /api/render. */
  async function applyCorrections({ score = null, events = null } = {}) {
    if (!result.value) return false
    lastAction = { type: 'correct', input: { score, events } }
    const { id, signal } = begin()
    try {
      const payload = await api.render({
        result_id: result.value.result_id,
        score: score || result.value.score,
        events,
        options: { ...target },
      }, signal)
      return settle(id, payload)
    } catch (err) {
      fail(id, err, { keepResult: true })
      return false
    }
  }

  function reviewAction(type, id, midi) {
    reviews.value = reviewReducer(reviews.value, { type, id, midi })
  }

  function acceptAllReviews() {
    reviews.value = reviewReducer(reviews.value, { type: 'accept-all' })
  }

  function adoptResult(payload) {
    if (!payload) return false
    requestId.value += 1
    abortCurrent()
    return settle(requestId.value, payload)
  }

  function reset() {
    requestId.value += 1
    abortCurrent()
    clearDebounce()
    result.value = null
    reviews.value = []
    source.value = null
    error.value = null
    status.value = 'idle'
    lastAction = null
  }

  function cancel() {
    requestId.value += 1
    abortCurrent()
    clearDebounce()
    if (status.value === 'loading') status.value = result.value ? 'ready' : 'idle'
  }

  function retry() {
    if (!lastAction) return Promise.resolve(false)
    if (lastAction.type === 'import') {
      return lastAction.input.file
        ? importFile(lastAction.input.file, lastAction.input.fmt)
        : importText(lastAction.input.text, lastAction.input.fmt)
    }
    if (lastAction.type === 'correct') return applyCorrections(lastAction.input)
    if (lastAction.type === 'interchange') return interchangeText(lastAction.input)
    return renderNow()
  }

  if (getCurrentScope()) {
    onScopeDispose(() => {
      abortCurrent()
      clearDebounce()
    })
  }

  return {
    status, result, error, source, reviews, options: target,
    loading, gate, canExport, exportReason, pending, confirmed, requestId,
    importFile, importText, importLibrary, interchangeText, adoptResult,
    setOptions, renderNow, applyCorrections,
    reviewAction, acceptAllReviews, reset, cancel, retry,
  }
}
