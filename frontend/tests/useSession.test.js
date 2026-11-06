import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { useSession } from '../src/composables/useSession.js'
import { TARGET_DEFAULTS } from '../src/constants.js'
import { deferred, makeResult } from './helpers.js'

const baseOptions = () => ({ ...TARGET_DEFAULTS })

afterEach(() => {
  vi.useRealTimers()
})

describe('useSession request lifecycle', () => {
  it('applies only the newest import response (race)', async () => {
    const first = deferred()
    const second = deferred()
    const api = {
      importScore: vi.fn(({ text }) => (text === 'first' ? first.promise : second.promise)),
      render: vi.fn(),
    }
    const session = useSession({ api, options: baseOptions(), debounceMs: 0 })
    const p1 = session.importText('first', 'tab')
    const p2 = session.importText('second', 'tab')
    second.resolve(makeResult({ title: '第二版' }))
    await p2
    first.resolve(makeResult({ title: '第一版' }))
    await p1
    expect(session.result.value.score.title).toBe('第二版')
    expect(session.status.value).toBe('ready')
  })

  it('debounces target changes and re-renders the current result', async () => {
    vi.useFakeTimers()
    const api = {
      importScore: vi.fn(),
      render: vi.fn(async () => makeResult({ title: '新目标', target: { backend: 'diatonic' } })),
    }
    const session = useSession({ api, options: baseOptions(), debounceMs: 300 })
    session.adoptResult(makeResult())
    session.setOptions({ backend: 'diatonic' })
    expect(api.render).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(299)
    expect(api.render).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(api.render).toHaveBeenCalledTimes(1)
    expect(session.result.value.score.title).toBe('新目标')
  })

  it('rejects a stale render that resolves after a newer one', async () => {
    vi.useFakeTimers()
    const old = deferred()
    const fresh = deferred()
    const api = {
      importScore: vi.fn(),
      render: vi.fn()
        .mockImplementationOnce(() => old.promise)
        .mockImplementationOnce(() => fresh.promise),
    }
    const session = useSession({ api, options: baseOptions(), debounceMs: 10 })
    session.adoptResult(makeResult({ title: '原结果' }))
    session.setOptions({ backend: 'diatonic' }, { immediate: true })
    session.setOptions({ backend: 'tremolo' }, { immediate: true })
    fresh.resolve(makeResult({ title: '最新' }))
    await flushPromises()
    old.resolve(makeResult({ title: '过期' }))
    await flushPromises()
    expect(session.result.value.score.title).toBe('最新')
  })

  it('gates export until reviews are resolved', () => {
    const review = { id: 'r1', kind: 'bend', measure: 1, note_midi: 60, tab: '1↑', status: 'pending' }
    const session = useSession({ api: {}, options: baseOptions() })
    session.adoptResult(makeResult({ reviews: [review] }))
    expect(session.canExport.value).toBe(false)
    expect(session.exportReason.value).toContain('复核')
    session.reviewAction('accept', 'r1')
    expect(session.canExport.value).toBe(true)
  })

  it('blocks export for unresolved target notes', () => {
    const session = useSession({ api: {}, options: baseOptions() })
    session.adoptResult(makeResult({ events: [{ index: 0, event_id: 'n0', kind: 'note', midi: 66, tab: null, flags: ['unresolved'], beats: 1, measure: 1 }] }))
    expect(session.canExport.value).toBe(false)
    expect(session.exportReason.value).toContain('未解决')
  })

  it('sends corrections through /api/render with events', async () => {
    const api = {
      render: vi.fn(async () => makeResult({ title: '校正后' })),
    }
    const session = useSession({ api, options: baseOptions() })
    session.adoptResult(makeResult())
    await session.applyCorrections({ events: [{ event_id: 'n0', kind: 'note', midi: 62, beats: 1 }] })
    expect(api.render).toHaveBeenCalledWith(
      expect.objectContaining({ result_id: expect.any(String), events: expect.any(Array) }),
      expect.anything(),
    )
    expect(session.result.value.score.title).toBe('校正后')
  })
})
