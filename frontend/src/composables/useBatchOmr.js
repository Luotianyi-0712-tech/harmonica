/** Serial front-end queue for OMR jobs (multiple images, one job at a time).
 *
 * The backend accepts exactly one image per OMR job (`POST /api/jobs/omr`), so
 * a pasted batch is recognised by reusing that endpoint one image after the
 * other. Serial by design: the 8G host runs OMR in a single worker thread and
 * two 1–2 GB model processes would exhaust memory (see backend/jobs.py).
 *
 * Every item exposes its own lifecycle so the page can render
 * "第 i/n 张 · 文件名 · 进度 · 错误" and switch between finished pages.
 */
import { computed, getCurrentScope, onScopeDispose, ref } from 'vue'
import { api as defaultApi, normalizeOptions } from '../api.js'
import { isAbort } from '../errors.js'

const TERMINAL = new Set(['succeeded', 'failed', 'cancelled'])

/** Build the multipart body the existing OMR endpoint expects. Kept here (not
 *  in a component) so the single-image and batch paths submit identical jobs. */
export function buildOmrForm(file, {
  notation = 'auto', engine = 'auto', page = 1, options = {},
  sourceInstrument = 'auto',
} = {}) {
  const form = new FormData()
  form.append('file', file, file?.name || 'score')
  form.append('notation', notation || 'auto')
  form.append('engine', engine || 'auto')
  form.append('page', String(page || 1))
  form.append('source_instrument', sourceInstrument || 'auto')
  form.append('options', JSON.stringify(normalizeOptions(options || {})))
  return form
}

/** Accept File or Blob (clipboard/ScoreSitePanel may hand us either). */
export function asUploadFile(value, fallbackName = 'score') {
  if (!value) return null
  if (typeof File === 'undefined' || value instanceof File) return value
  try {
    const type = value.type || 'application/octet-stream'
    const ext = type === 'application/pdf' ? 'pdf' : (type.split('/')[1] || 'png')
    return new File([value], value.name || `${fallbackName}.${ext}`, { type })
  } catch (_) {
    return value
  }
}

function errorShape(err, fallback = '识别失败') {
  const source = err && typeof err === 'object' ? err : {}
  return {
    code: source.code || 'ERR_INTERNAL',
    message: source.message || fallback,
    detail: source.detail || '',
    retryable: Boolean(source.retryable),
    stage: source.stage || '',
  }
}

export function useBatchOmr({
  api = defaultApi,
  intervalMs = 1000,
  documentRef = typeof document !== 'undefined' ? document : null,
} = {}) {
  const items = ref([])
  const running = ref(false)
  const stopped = ref(false)

  const total = computed(() => items.value.length)
  const finishedCount = computed(
    () => items.value.filter((item) => TERMINAL.has(item.status)).length,
  )
  const succeededItems = computed(
    () => items.value.filter((item) => item.status === 'succeeded' && item.result),
  )
  const failedItems = computed(
    () => items.value.filter((item) => item.status === 'failed'),
  )
  const cancelledCount = computed(
    () => items.value.filter((item) => item.status === 'cancelled').length,
  )
  const results = computed(() => succeededItems.value.map((item) => ({
    id: item.id,
    index: item.index,
    name: item.name,
    file: item.file,
    result: item.result,
  })))
  const current = computed(
    () => items.value.find((item) => item.status === 'running') || null,
  )
  const currentIndex = computed(() => (current.value ? current.value.index : -1))
  const done = computed(() => total.value > 0 && finishedCount.value === total.value)
  const allSucceeded = computed(
    () => total.value > 0 && succeededItems.value.length === total.value,
  )
  const percent = computed(() => {
    if (!items.value.length) return 0
    const sum = items.value.reduce((acc, item) => {
      if (TERMINAL.has(item.status)) return acc + 1
      return acc + Math.max(0, Math.min(1, Number(item.progress) || 0))
    }, 0)
    return Math.round((sum / items.value.length) * 100)
  })

  let sequence = 0
  let sleepTimer = null
  let sleepResolve = null
  let donePromise = null
  let doneResolve = null
  let runSettings = {}

  function clearSleep() {
    if (sleepTimer) {
      clearTimeout(sleepTimer)
      sleepTimer = null
    }
    if (sleepResolve) {
      const resolve = sleepResolve
      sleepResolve = null
      resolve()
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => {
      sleepResolve = resolve
      sleepTimer = setTimeout(() => {
        sleepTimer = null
        sleepResolve = null
        resolve()
      }, Math.max(0, ms))
    })
  }

  function newDonePromise() {
    if (!donePromise) {
      donePromise = new Promise((resolve) => { doneResolve = resolve })
    }
    return donePromise
  }

  function settleDone() {
    const resolve = doneResolve
    doneResolve = null
    donePromise = null
    if (resolve) resolve(true)
  }

  function makeItem(file, index) {
    sequence += 1
    return {
      id: `batch-${sequence}`,
      index,
      file,
      name: file?.name || `粘贴图片 ${index + 1}`,
      size: Number(file?.size) || 0,
      status: 'queued',
      stage: '',
      message: '等待识别…',
      progress: 0,
      submitted: false,
      jobId: null,
      result: null,
      error: null,
      partial: false,
    }
  }

  function resetItem(item) {
    item.status = 'queued'
    item.stage = ''
    item.message = '等待识别…'
    item.progress = 0
    item.submitted = false
    item.jobId = null
    item.result = null
    item.error = null
    item.partial = false
  }

  function failItem(item, err) {
    item.status = 'failed'
    item.stage = 'failed'
    item.error = errorShape(err)
    item.message = item.error.message
  }

  function applySnapshot(item, snapshot) {
    if (!snapshot) return
    item.submitted = true
    const status = snapshot.status || ''
    if (snapshot.stage) item.stage = snapshot.stage
    if (snapshot.message) item.message = snapshot.message
    if (snapshot.progress != null) item.progress = Number(snapshot.progress) || 0
    if (snapshot.result) item.result = snapshot.result
    if (snapshot.error) item.error = errorShape(snapshot.error)
    if (status === 'succeeded') {
      item.status = 'succeeded'
      item.progress = 1
      item.stage = snapshot.stage || 'done'
      item.message = snapshot.message || '识别完成'
      // OMR can recognise a page but fail to parse it into a score (a common
      // outcome for 简谱 photos with lyrics). Keep the editable text/omr
      // payload, but surface the page as “partial” instead of a clean success
      // so the user is pointed at 人工校正 / 去原站.
      const body = snapshot.result || {}
      if (body.partial === true || !body.score) {
        item.partial = true
        item.message = body.message || '识别不完整：已保留可编辑文本，建议去原站下载清晰图'
      }
      return
    }
    if (status === 'failed') {
      item.status = 'failed'
      return
    }
    if (status === 'cancelled') {
      item.status = 'cancelled'
      return
    }
    if (status === 'running' || status === 'queued') {
      /* Once submitted the item is “in the queue / recognising” from the
       * page's point of view; the server stage/message carries the detail. */
      item.status = 'running'
    }
  }

  async function pollItem(item) {
    let failures = 0
    while (!stopped.value && item.status === 'running' && item.jobId) {
      await sleep(intervalMs)
      if (stopped.value || item.status !== 'running') return
      if (documentRef && documentRef.hidden) continue
      try {
        const snapshot = await api.getJob(item.jobId)
        failures = 0
        applySnapshot(item, snapshot)
        if (TERMINAL.has(item.status)) return
      } catch (err) {
        if (stopped.value || item.status === 'cancelled') return
        if (isAbort(err)) return
        if (err?.code === 'ERR_JOB_NOT_FOUND') {
          failItem(item, {
            code: 'ERR_JOB_NOT_FOUND',
            message: err.message || '作业已过期，请重试',
            retryable: true,
            stage: 'poll',
          })
          return
        }
        failures += 1
        item.message = `轮询失败，重试第 ${failures} 次…`
        await sleep(Math.min(8000, intervalMs * 2 ** Math.min(failures, 3)))
      }
    }
  }

  async function runItem(item) {
    if (stopped.value || item.status === 'cancelled') return
    item.status = 'running'
    item.submitted = false
    item.jobId = null
    item.result = null
    item.error = null
    item.progress = 0
    item.stage = 'queued'
    item.message = '提交识别…'

    let submission = null
    try {
      const build = typeof runSettings.formFactory === 'function'
        ? runSettings.formFactory
        : buildOmrForm
      submission = await api.startJob('omr', build(item.file, { ...runSettings }))
    } catch (err) {
      if (!stopped.value && item.status !== 'cancelled') failItem(item, err)
      return
    }

    if (stopped.value || item.status === 'cancelled') {
      const jobId = submission?.job_id
      if (jobId) {
        try { await api.cancelJob(jobId) } catch (_) { /* best effort */ }
      }
      return
    }

    item.submitted = true
    item.jobId = submission?.job_id || null
    if (submission?.stage) item.stage = submission.stage
    if (submission?.message) item.message = submission.message
    if (submission?.progress != null) item.progress = Number(submission.progress) || 0
    if (submission?.result) {
      item.result = submission.result
      item.status = 'succeeded'
      item.progress = 1
      return
    }
    if (!item.jobId) {
      failItem(item, { code: 'ERR_INTERNAL', message: '作业未返回 job_id' })
      return
    }
    await pollItem(item)
  }

  async function runQueue(indices) {
    for (const index of indices) {
      if (stopped.value) break
      const item = items.value[index]
      if (!item || TERMINAL.has(item.status) || item.status === 'cancelled') continue
      await runItem(item)
    }
    if (stopped.value) {
      items.value.forEach((item) => {
        if (TERMINAL.has(item.status)) return
        item.status = 'cancelled'
        item.stage = 'cancelled'
        item.message = '已取消'
      })
    }
    running.value = false
    clearSleep()
    settleDone()
  }

  function startQueue(indices) {
    const promise = newDonePromise()
    stopped.value = false
    running.value = true
    runQueue(indices)
    return promise
  }

  /** Replace the queue with `files` and run them serially (add order). */
  function run(files, settings = {}) {
    const list = Array.from(files || [])
      .filter(Boolean)
      .map((file, index) => asUploadFile(file, `粘贴图片 ${index + 1}`))
    if (!list.length) return Promise.resolve(false)
    reset()
    runSettings = { ...settings }
    items.value = list.map(makeItem)
    return startQueue(items.value.map((item) => item.index))
  }

  /** Convenience entry for other panels (e.g. ScoreSitePanel `pick-image`):
   *  `startFiles(files, {notation, engine, page, options})` starts a fresh
   *  serial queue and resolves when it ends. Same behaviour as `run`, with
   *  explicit OMR defaults. */
  function startFiles(files, settings = {}) {
    return run(files, {
      notation: settings.notation || 'auto',
      engine: settings.engine || 'auto',
      page: settings.page || 1,
      options: settings.options || {},
      ...settings,
    })
  }

  /** Retry one failed/cancelled image without touching the other results. */
  function retry(index) {
    if (running.value) return false
    const item = items.value[index]
    if (!item || !TERMINAL.has(item.status)) return false
    resetItem(item)
    return startQueue([index])
  }

  /** Retry every failed/cancelled image in order. */
  function retryFailed() {
    if (running.value) return false
    const indices = items.value
      .filter((item) => item.status === 'failed' || item.status === 'cancelled')
      .map((item) => item.index)
    if (!indices.length) return false
    indices.forEach((index) => resetItem(items.value[index]))
    return startQueue(indices)
  }

  /** Cancel the active job and mark every unfinished image cancelled. */
  async function cancel() {
    if (!items.value.length) return false
    stopped.value = true
    clearSleep()
    const active = items.value.find((item) => item.status === 'running' && item.jobId)
    if (active) {
      try { await api.cancelJob(active.jobId) } catch (_) { /* best effort */ }
    }
    items.value.forEach((item) => {
      if (TERMINAL.has(item.status)) return
      item.status = 'cancelled'
      item.stage = 'cancelled'
      item.message = '已取消'
    })
    running.value = false
    settleDone()
    return true
  }

  function reset() {
    stopped.value = true
    clearSleep()
    settleDone()
    items.value = []
    running.value = false
    runSettings = {}
  }

  if (getCurrentScope()) {
    onScopeDispose(() => {
      stopped.value = true
      clearSleep()
    })
  }

  return {
    items, running, total, finishedCount, succeededItems, failedItems,
    cancelledCount, results, current, currentIndex, done, allSucceeded, percent,
    run, startFiles, retry, retryFailed, cancel, reset,
  }
}
