/** Mock implementations behind api.js when the M4 API is not deployed.
 *
 * Every payload is marked `mock: true`; the UI shows a small "演示数据" badge
 * and the same component code paths run as with the real API.
 */
import { ApiError } from '../errors.js'
import { buildMockResult, mockResultForLibrary } from './data.js'
import { buildMidi, buildPdf, exportFilename, svgToPngBlob } from './export.js'

const results = new Map()
const jobs = new Map()
let resultSeq = 0
let jobSeq = 0

export const MOCK_LIBRARY = [
  {
    id: 'mutopia-minuet', title: 'Minuet in G', composer: 'J.S. Bach',
    tier: 'A', source: 'Mutopia', license: 'CC0-1.0', key: 'G', meter: '3/4',
    genre: 'Baroque', duration: 92, page_url: null, file_url: null,
  },
  {
    id: 'mutopia-ode', title: 'Ode to Joy', composer: 'L. van Beethoven',
    tier: 'A', source: 'Mutopia', license: 'CC0-1.0', key: 'C', meter: '4/4',
    genre: 'Classical', duration: 114, page_url: null, file_url: null,
  },
  {
    id: 'pdmx-amazing-grace', title: 'Amazing Grace', composer: 'Traditional',
    tier: 'A', source: 'PDMX', license: 'Public Domain', key: 'G', meter: '3/4',
    genre: 'Hymn', duration: 78, page_url: null, file_url: null,
  },
  {
    id: 'pdmx-twinkle', title: 'Twinkle Twinkle Little Star', composer: 'Traditional',
    tier: 'A', source: 'PDMX', license: 'Public Domain', key: 'C', meter: '4/4',
    genre: 'Children', duration: 46, page_url: null, file_url: null,
  },
  {
    id: 'mutopia-clementi', title: 'Sonatina Op.36 No.1', composer: 'M. Clementi',
    tier: 'A', source: 'Mutopia', license: 'CC BY-SA 4.0', key: 'C', meter: '4/4',
    genre: 'Classical', duration: 240, page_url: null, file_url: null,
  },
  {
    id: 'ext-musescore-moonlight', title: 'Moonlight Sonata (1st mvt)', composer: 'L. van Beethoven',
    tier: 'B', source: 'MuseScore', license: '查看原站许可', key: 'C#', meter: '4/4',
    genre: 'Classical', duration: 360, page_url: 'https://musescore.com/',
    file_url: null, search_url: 'https://musescore.com/sheetmusic?text=moonlight%20sonata',
  },
  {
    id: 'ext-imslp-canon', title: 'Canon in D', composer: 'J. Pachelbel',
    tier: 'B', source: 'IMSLP', license: 'Public Domain', key: 'D', meter: '4/4',
    genre: 'Baroque', duration: 300, page_url: 'https://imslp.org/',
    file_url: null, search_url: 'https://imslp.org/index.php?title=Special:Search&search=canon',
  },
  {
    id: 'ext-bitmidi-aria', title: 'Aria (Goldberg)', composer: 'J.S. Bach',
    tier: 'B', source: 'BitMidi', license: 'Public Domain', key: 'G', meter: '3/4',
    genre: 'Baroque', duration: 210, page_url: 'https://bitmidi.com/',
    file_url: null, search_url: 'https://bitmidi.com/search?q=goldberg',
  },
]

function remember(result) {
  results.set(result.result_id, result)
  return result
}

function asMock(result, reason = 'M4 API 未就绪，当前为演示数据') {
  return remember({ ...result, mock: true, fallback_reason: reason })
}

function inputTitle(input) {
  const name = input?.file?.name || input?.source?.name || ''
  return name.replace(/\.[^.]+$/, '') || '小星星变奏'
}

export function mockImport(input = {}) {
  const fmt = input.fmt || 'auto'
  const kind = input.file ? 'file' : 'text'
  const text = String(input.text || '')
  if (!input.file && !text.trim()) {
    throw new ApiError({ code: 'ERR_FORMAT', message: '请提供乐谱文件或文本', status: 400 })
  }
  const result = buildMockResult({
    input: {
      kind: fmt === 'tab' || fmt === 'jianpu-text' ? 'text' : 'midi',
      name: inputTitle(input),
      url: null, license: null,
    },
    options: input.options,
    title: inputTitle(input),
  })
  if (fmt === 'tab') {
    result.fidelity.rhythm_exact = false
    result.fidelity.lost = ['tab 输入每音 1 拍，节奏按默认值']
  }
  if (fmt === 'auto' && text && /[↑↓]|\b\d+[bBdD]/.test(text)) {
    result.fidelity.rhythm_exact = false
    result.fidelity.lost = ['文本输入缺少时值，按默认 1 拍/音']
  }
  return asMock(result, 'M4 API 未就绪，/api/import 使用演示数据')
}

export function mockInterchange(input = {}) {
  const text = String(input.text || '').trim()
  if (!text) {
    throw new ApiError({ code: 'ERR_FORMAT', message: '请粘贴 tab、音名或简谱文本', status: 400 })
  }
  const fmt = input.fmt && input.fmt !== 'auto' ? input.fmt : 'auto'
  const looksTab = /[↑↓]|\b\d{1,2}[bBdD](s?)/.test(text)
  const looksName = /\b[A-G][#b]?\d\b/.test(text)
  const kind = fmt === 'tab' || looksTab ? 'tab' : fmt === 'note-names' || looksName ? 'note-names' : 'jianpu-text'
  const result = buildMockResult({
    input: { kind: 'text', name: '互转预览', url: null, license: null },
    options: { ...input.target, ...input.options },
    title: '互转预览',
    composer: '粘贴文本',
  })
  result.input = { kind: 'text', name: '互转预览', url: null, license: null, fmt: kind }
  result.fidelity = {
    ...result.fidelity,
    rhythm_exact: kind !== 'tab',
    key_preserved: /#harp\s+v2/i.test(text) || kind === 'jianpu-text',
    lost: kind === 'tab' ? ['tab 输入每音 1 拍，已按默认时值展开'] : [],
  }
  return asMock(result, 'M4 API 未就绪，/api/interchange 使用演示数据')
}

function patternFrom(events) {
  if (!Array.isArray(events) || !events.length) return null
  return events
    .filter((e) => e && (e.kind === 'rest' || e.is_rest || e.midi != null))
    .map((e) => {
      const rest = e.kind === 'rest' || Boolean(e.is_rest)
      return { midi: rest ? null : Number(e.midi),
        beats: Number(e.beats ?? e.duration ?? 1), rest }
    })
}

export function mockRender(payload = {}) {
  const base = (payload.result_id && results.get(payload.result_id)) || null
  const options = { ...(base?.target || {}), ...(payload.options || {}) }
  const events = payload.events || payload.score?.voices?.[0]?.notes
  const pattern = patternFrom(events)
  const result = buildMockResult({
    options,
    input: base?.input || { kind: 'mock', name: '演示数据' },
    title: payload.score?.title || base?.score?.title || '小星星变奏',
    baseFifths: base?._baseFifths ?? 0,
    eventPattern: pattern,
  })
  return asMock(result, 'M4 API 未就绪，/api/render 使用演示数据')
}

export async function mockExport(payload = {}) {
  const result = payload.result || (payload.result_id && results.get(payload.result_id))
  if (!result) throw new ApiError({ code: 'ERR_EXPORT', message: '没有可导出的结果', status: 500 })
  const format = payload.format || 'text'
  const filename = exportFilename(result, format)
  const svg = result.layers?.jianpu?.svg || ''
  if (format === 'svg') {
    return { blob: new Blob([svg], { type: 'image/svg+xml' }), filename }
  }
  if (format === 'midi') {
    const midi = buildMidi({
      melody: result.melody, tempo: result.score?.tempo || 96,
      fifths: result.score?.fifths || 0, meter: result.score?.meter || '4/4',
    })
    return { blob: new Blob([midi], { type: 'audio/midi' }), filename }
  }
  if (format === 'pdf') {
    const lines = [
      result.score?.title || 'Harmonica tab',
      result.score?.composer || '',
      '',
      ...String(result.layers?.tab_text || '').split('\n'),
    ]
    return { blob: new Blob([buildPdf(lines)], { type: 'application/pdf' }), filename }
  }
  if (format === 'png') {
    return { blob: await svgToPngBlob(svg), filename }
  }
  const text = result.layers?.tab_text || ''
  return { blob: new Blob([text], { type: 'text/plain;charset=utf-8' }), filename }
}

export function mockSearchLibrary(params = {}) {
  const q = String(params.q || '').trim().toLowerCase()
  const tier = params.tier || 'all'
  const page = Math.max(1, Number(params.page) || 1)
  const pageSize = Math.max(1, Number(params.page_size) || 20)
  const filtered = MOCK_LIBRARY.filter((item) => {
    if (tier !== 'all' && item.tier !== tier) return false
    if (!q) return true
    return `${item.title} ${item.composer} ${item.genre} ${item.source}`.toLowerCase().includes(q)
  })
  return {
    schema: 'harp-library/v1', mock: true, page, page_size: pageSize,
    total: filtered.length, items: filtered.slice((page - 1) * pageSize, page * pageSize),
  }
}

export function mockImportLibrary(id, options = {}) {
  const item = MOCK_LIBRARY.find((x) => x.id === id)
  if (!item) throw new ApiError({ code: 'ERR_LIBRARY_NOT_FOUND', message: '曲目不存在', status: 404 })
  if (item.tier === 'B') {
    throw new ApiError({
      code: 'ERR_LIBRARY_TIER', message: 'B 级曲目不提供站内下载，请去原站下载',
      status: 403, retryable: false,
    })
  }
  return asMock(mockResultForLibrary(item, options), 'M4 API 未就绪，曲库转换使用演示数据')
}

const JOB_STAGES = {
  omr: ['preprocess', 'classify', 'recognize', 'normalize', 'render'],
  audio: ['decode', 'transcribe', 'quantize', 'key', 'score'],
}

function scheduleJob(job) {
  const stages = JOB_STAGES[job.kind] || JOB_STAGES.omr
  job.status = 'running'
  job.stage = stages[0]
  job.message = `正在${stages[0]}…`
  let i = 0
  const tick = () => {
    if (job.status === 'cancelled') return
    if (i >= stages.length) {
      job.status = 'succeeded'
      job.progress = 1
      job.stage = 'done'
      job.message = '完成'
      job.result = asMock(buildMockResult({
        input: { kind: job.kind === 'omr' ? 'image' : 'audio',
          name: job.kind === 'omr' ? 'demo-score.png' : 'demo-hum.wav' },
        title: job.kind === 'omr' ? '图片识别演示' : '音频转写演示',
        composer: job.kind === 'omr' ? 'OMR mock' : 'Audio mock',
        options: job._options || {},
      }), 'M4 API 未就绪，作业结果为演示数据')
      job.timers = []
      return
    }
    job.stage = stages[i]
    job.progress = Math.min(0.95, (i + 1) / stages.length)
    job.message = `正在${stages[i]}…`
    i += 1
    job.timers.push(setTimeout(tick, 260))
  }
  job.timers = [setTimeout(tick, 100)]
}

export function mockStartJob(kind, payload = {}) {
  if (!['omr', 'audio'].includes(kind)) {
    throw new ApiError({ code: 'ERR_FORMAT', message: `未知作业类型：${kind}`, status: 400 })
  }
  let jobOptions = {}
  try {
    const rawOptions = payload && typeof payload.get === 'function' ? payload.get('options') : null
    if (rawOptions) jobOptions = JSON.parse(rawOptions)
  } catch (_) { jobOptions = {} }
  jobSeq += 1
  const job = {
    schema: 'harp-job/v1', job_id: `mock-job-${jobSeq}`, kind,
    status: 'queued', stage: 'queued', progress: 0, message: '排队中',
    partial: false, result: null, error: null, mock: true,
    created_at: new Date().toISOString(), timers: [],
    _input: payload, _options: jobOptions,
  }
  jobs.set(job.job_id, job)
  scheduleJob(job)
  return publicJob(job)
}

function publicJob(job) {
  const { timers, _input, _options, ...rest } = job
  return { ...rest }
}

export function mockGetJob(id) {
  const job = jobs.get(id)
  if (!job) throw new ApiError({ code: 'ERR_JOB_NOT_FOUND', message: '作业不存在或已过期', status: 410 })
  return publicJob(job)
}

export function mockCancelJob(id) {
  const job = jobs.get(id)
  if (!job) throw new ApiError({ code: 'ERR_JOB_NOT_FOUND', message: '作业不存在或已过期', status: 410 })
  if (!['succeeded', 'failed', 'cancelled'].includes(job.status)) {
    job.status = 'cancelled'
    job.message = '已取消'
    job.timers.forEach((t) => clearTimeout(t))
    job.timers = []
  }
  return { cancelled: true }
}

export function mockHealth() {
  return { ok: true, mock: true, version: 'v2-m5' }
}

export function __resetMock() {
  results.clear()
  jobs.forEach((job) => job.timers.forEach((t) => clearTimeout(t)))
  jobs.clear()
  resultSeq = 0
  jobSeq = 0
}
