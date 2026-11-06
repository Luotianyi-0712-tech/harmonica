import { afterEach, describe, expect, it, vi } from 'vitest'
import { setApiMode } from '../src/api.js'
import * as api from '../src/api.js'
import { ApiError, apiErrorFrom } from '../src/errors.js'
import { makeResult } from './helpers.js'

afterEach(() => {
  setApiMode('auto')
  vi.unstubAllGlobals()
})

describe('api contract', () => {
  it('builds the /api/import multipart form', async () => {
    const file = new File(['x'], 'score.mid', { type: 'audio/midi' })
    const form = api.buildImportForm({ file, fmt: 'midi', options: { backend: 'chromatic' } })
    expect(form.get('fmt')).toBe('midi')
    expect(form.get('options')).toBe(JSON.stringify({ backend: 'chromatic' }))
    expect(form.get('file')).toBeTruthy()
    const textForm = api.buildImportForm({ text: '4B', fmt: 'tab', options: {} })
    expect(textForm.get('text')).toBe('4B')
  })

  it('maps harp key to the frozen M4 Options fields', () => {
    const opts = api.normalizeOptions({ backend: 'diatonic', harp_key: 'G', position: 1 })
    expect(opts.apply_key_adaptation).toBe('G')
    expect(opts.harp_key_midi).toBe(67)
    expect(api.normalizeOptions({ backend: 'chromatic', harp_key: 'C' }).apply_key_adaptation).toBeUndefined()
  })

  it('normalizes error payloads', () => {
    const err = apiErrorFrom({ code: 'ERR_OMR', message: '识别失败', retryable: false, stage: 'recognize' }, 422)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('ERR_OMR')
    expect(err.status).toBe(422)
    expect(err.stage).toBe('recognize')
  })

  it('posts to /api/import in live mode', async () => {
    setApiMode('live')
    const payload = makeResult()
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => payload,
      text: async () => '',
    }))
    vi.stubGlobal('fetch', fetchMock)
    const result = await api.importScore({ text: '4B', fmt: 'tab', options: {} })
    expect(result.result_id).toBe(payload.result_id)
    expect(fetchMock).toHaveBeenCalledWith('/api/import', expect.objectContaining({ method: 'POST' }))
  })

  it('falls back to mocks when the backend is missing', async () => {
    setApiMode('auto')
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, text: async () => '{}' })))
    const result = await api.importScore({ text: '4B 5D', fmt: 'tab', options: {} })
    expect(result.mock).toBe(true)
    expect(result.schema).toBe('harp-tab/v2')
    expect(result.events.length).toBeGreaterThan(0)
  })


  it('uses the v2 library piece convert path', async () => {
    setApiMode('live')
    const payload = makeResult()
    const fetchMock = vi.fn(async () => ({
      ok: true, status: 200, json: async () => payload, text: async () => '',
    }))
    vi.stubGlobal('fetch', fetchMock)
    await api.importLibrary('pdmx:123', { backend: 'chromatic' })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/library/pieces/pdmx%3A123/convert',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('returns a blob for mock exports', async () => {
    setApiMode('mock')
    const imported = await api.importScore({ text: '1 2', fmt: 'jianpu-text', options: {} })
    const out = await api.exportResult({ result: imported, format: 'text' })
    expect(out.blob).toBeInstanceOf(Blob)
    expect(out.filename).toMatch(/\.txt$/)
  })
})
