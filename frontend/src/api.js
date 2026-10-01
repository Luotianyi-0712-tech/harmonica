export async function apiConvert(formData) {
  const res = await fetch('/api/convert', { method: 'POST', body: formData })
  return parseResponse(res)
}

export async function apiParseTab(text, fmt = 'auto') {
  const res = await fetch('/api/parse-tab', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, fmt }),
  })
  return parseResponse(res)
}

export async function apiConvertTab(payload) {
  const res = await fetch('/api/convert-tab', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseResponse(res)
}

export async function apiMidiTab(payload) {
  const res = await fetch('/api/midi-tab', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseBlob(res)
}

export async function apiSamples() {
  const res = await fetch('/api/samples')
  return parseResponse(res)
}

export async function apiOmrEngines() {
  const res = await fetch('/api/omr/engines')
  return parseResponse(res)
}

export async function apiOmr(formData) {
  const res = await fetch('/api/omr', { method: 'POST', body: formData })
  return parseResponse(res)
}

export async function apiOmrMidi(musicxml) {
  const res = await fetch('/api/omr/midi', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ musicxml }),
  })
  return parseBlob(res)
}

export function buildOmrForm({ file, engine = '', chosen_voice = null,
                               include_accompaniment = false, tempo = 90 }) {
  const fd = new FormData()
  fd.append('file', file)
  if (engine) fd.append('engine', engine)
  if (chosen_voice != null && chosen_voice >= 0) fd.append('chosen_voice', String(chosen_voice))
  fd.append('include_accompaniment', include_accompaniment ? 'true' : 'false')
  fd.append('tempo', String(tempo))
  return fd
}

export async function apiMidi(formData) {
  const res = await fetch('/api/midi', { method: 'POST', body: formData })
  return parseBlob(res)
}

async function parseBlob(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw apiError(body, `请求失败（${res.status}）`)
  }
  return res.blob()
}

async function parseResponse(res) {
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw apiError(body, `请求失败（${res.status}）`)
  }
  return body
}

function apiError(body, fallback) {
  const err = new Error(errorMessage(body, fallback))
  err.code = body && body.code ? body.code : ''
  return err
}

export function errorMessage(body, fallback = '请求失败') {
  if (body && typeof body === 'object') {
    if (body.message) return body.message
    if (body.detail && typeof body.detail === 'object' && body.detail.message) {
      return body.detail.message
    }
    if (typeof body.detail === 'string' && body.detail) return body.detail
  }
  return fallback
}

export function buildConvertForm({ file = null, text = null, fmt = null, options = {} }) {
  const fd = new FormData()
  if (file) fd.append('file', file)
  if (text !== null) fd.append('text', text)
  if (fmt) fd.append('fmt', fmt)
  fd.append('backend', options.backend || 'chromatic')
  fd.append('bend_level', options.bend_level || 'L2')
  fd.append('overblow', options.overblow ? 'true' : 'false')
  if (options.harp_key_midi != null) fd.append('harp_key_midi', String(options.harp_key_midi))
  if (options.chosen_voice != null) fd.append('chosen_voice', String(options.chosen_voice))
  fd.append('include_accompaniment', options.include_accompaniment ? 'true' : 'false')
  fd.append('transpose_semitones', String(options.transpose_semitones || 0))
  if (options.apply_key_adaptation) fd.append('apply_key_adaptation', options.apply_key_adaptation)
  fd.append('suggest_adaptation', options.suggest_adaptation ? 'true' : 'false')
  return fd
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}
