/** Async job polling (contracts §6): 1 s polling, 1/2/4 s backoff on errors,
 *  pause while the tab is hidden, cooperative cancel on terminal states.
 */
import { computed, getCurrentScope, onScopeDispose, ref } from 'vue'
import { api as defaultApi } from '../api.js'
import { isAbort } from '../errors.js'

const TERMINAL = new Set(['succeeded', 'failed', 'cancelled'])

export function useJob({
  api = defaultApi,
  intervalMs = 1000,
  documentRef = typeof document !== 'undefined' ? document : null,
} = {}) {
  const status = ref('idle')
  const jobId = ref(null)
  const kind = ref('')
  const stage = ref('')
  const message = ref('')
  const progress = ref(0)
  const partial = ref(false)
  const result = ref(null)
  const error = ref(null)
  const job = ref(null)

  const active = computed(() => ['queued', 'running'].includes(status.value))
  const cancelled = computed(() => status.value === 'cancelled')

  let timer = null
  let attempt = 0
  let started = false
  let hiddenHandler = null

  function clearTimer() {
    if (timer) clearTimeout(timer)
    timer = null
  }

  function stopPolling() {
    clearTimer()
    started = false
  }

  function applySnapshot(snapshot) {
    if (!snapshot) return
    job.value = snapshot
    status.value = snapshot.status || status.value
    stage.value = snapshot.stage || ''
    message.value = snapshot.message || ''
    progress.value = Number(snapshot.progress || 0)
    partial.value = Boolean(snapshot.partial)
    if (snapshot.result) result.value = snapshot.result
    if (snapshot.error) error.value = snapshot.error
    if (TERMINAL.has(status.value)) stopPolling()
  }

  function schedule(delay) {
    clearTimer()
    if (!active.value) return
    if (documentRef && documentRef.hidden) return
    timer = setTimeout(poll, delay)
  }

  async function poll() {
    timer = null
    if (!active.value || !jobId.value) return
    try {
      const snapshot = await api.getJob(jobId.value)
      attempt = 0
      applySnapshot(snapshot)
      if (active.value) schedule(intervalMs)
    } catch (err) {
      if (isAbort(err) || !started) return
      if (err?.code === 'ERR_JOB_NOT_FOUND') {
        status.value = 'failed'
        error.value = {
          code: 'ERR_JOB_NOT_FOUND', message: err.message || '作业已过期，请重试',
          retryable: true,
        }
        stopPolling()
        return
      }
      attempt += 1
      const delay = Math.min(8000, intervalMs * 2 ** Math.min(attempt, 3))
      schedule(delay)
    }
  }

  async function start(type, payload) {
    stopPolling()
    reset()
    kind.value = type
    status.value = 'queued'
    progress.value = 0
    stage.value = 'queued'
    message.value = '排队中…'
    started = true
    try {
      const submission = await api.startJob(type, payload)
      jobId.value = submission.job_id
      status.value = submission.status || 'queued'
      stage.value = submission.stage || 'queued'
      if (submission.result) result.value = submission.result
      schedule(intervalMs)
      return submission
    } catch (err) {
      started = false
      status.value = 'failed'
      error.value = {
        code: err?.code || 'ERR_INTERNAL',
        message: err?.message || '作业提交失败',
        retryable: Boolean(err?.retryable),
      }
      return null
    }
  }

  async function cancel() {
    if (!jobId.value) return false
    stopPolling()
    try {
      await api.cancelJob(jobId.value)
    } catch (_) {
      /* Cancel is best effort; mark local state either way. */
    }
    status.value = 'cancelled'
    message.value = '已取消'
    return true
  }

  function reset() {
    stopPolling()
    jobId.value = null
    kind.value = ''
    stage.value = ''
    message.value = ''
    progress.value = 0
    partial.value = false
    result.value = null
    error.value = null
    job.value = null
    status.value = 'idle'
    attempt = 0
    started = false
  }

  function resumeIfHiddenBecameVisible() {
    if (documentRef && !documentRef.hidden && active.value && !timer) {
      schedule(0)
    }
  }

  if (documentRef && documentRef.addEventListener) {
    hiddenHandler = resumeIfHiddenBecameVisible
    documentRef.addEventListener('visibilitychange', hiddenHandler)
  }
  if (getCurrentScope()) {
    onScopeDispose(() => {
      stopPolling()
      if (documentRef && hiddenHandler && documentRef.removeEventListener) {
        documentRef.removeEventListener('visibilitychange', hiddenHandler)
      }
    })
  }

  return {
    status, jobId, kind, stage, message, progress, partial, result, error, job,
    active, cancelled, start, cancel, reset, poll,
  }
}
