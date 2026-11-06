import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useJob } from '../src/composables/useJob.js'
import { makeResult } from './helpers.js'

const flush = () => Promise.resolve().then(() => Promise.resolve())

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  vi.useRealTimers()
})

describe('useJob', () => {
  it('polls until succeeded and exposes the result', async () => {
    const result = makeResult({ title: '识别结果' })
    const api = {
      startJob: vi.fn(async () => ({ job_id: 'j1', status: 'queued', kind: 'omr' })),
      getJob: vi.fn()
        .mockResolvedValueOnce({ job_id: 'j1', status: 'running', stage: 'recognize', progress: 0.4, message: '识别中' })
        .mockResolvedValueOnce({ job_id: 'j1', status: 'succeeded', stage: 'done', progress: 1, result }),
      cancelJob: vi.fn(),
    }
    const job = useJob({ api, intervalMs: 10, documentRef: null })
    await job.start('omr', { file: 'x' })
    expect(job.status.value).toBe('queued')
    await vi.advanceTimersByTimeAsync(10)
    await flush()
    expect(job.status.value).toBe('running')
    expect(job.progress.value).toBeCloseTo(0.4)
    await vi.advanceTimersByTimeAsync(10)
    await flush()
    expect(job.status.value).toBe('succeeded')
    expect(job.result.value.score.title).toBe('识别结果')
    expect(job.active.value).toBe(false)
  })

  it('cancels an active job', async () => {
    const api = {
      startJob: vi.fn(async () => ({ job_id: 'j2', status: 'queued' })),
      getJob: vi.fn(),
      cancelJob: vi.fn(async () => ({ cancelled: true })),
    }
    const job = useJob({ api, intervalMs: 1000, documentRef: null })
    await job.start('audio', {})
    await job.cancel()
    expect(api.cancelJob).toHaveBeenCalledWith('j2')
    expect(job.status.value).toBe('cancelled')
  })

  it('stops polling on failed and reports the error', async () => {
    const api = {
      startJob: vi.fn(async () => ({ job_id: 'j3', status: 'queued' })),
      getJob: vi.fn().mockRejectedValue(Object.assign(new Error('过期'), { code: 'ERR_JOB_NOT_FOUND' })),
      cancelJob: vi.fn(),
    }
    const job = useJob({ api, intervalMs: 10, documentRef: null })
    await job.start('omr', {})
    await vi.advanceTimersByTimeAsync(10)
    await flush()
    expect(job.status.value).toBe('failed')
    expect(job.error.value.code).toBe('ERR_JOB_NOT_FOUND')
    expect(job.active.value).toBe(false)
  })
})
