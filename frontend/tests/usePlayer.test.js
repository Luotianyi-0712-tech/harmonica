/** Playback regression tests for the P0 "all notes at t=0" bug.
 *
 * Fixture provenance: `fixtures/twinkle42_payload.json` is a real
 * `POST /api/render` response from the fixed backend, rendered from the score
 * of the library piece "Twinkle Twinkle Little Star (Easy)" (P0 field report:
 * 42 melody notes, 6 distinct midi, tempo 72). Visual jianpu layers and review
 * metadata that playback never reads were trimmed; `events`, `melody`,
 * `score.tempo`, measures and target are untouched backend output.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../src/api.js', () => ({
  loadSampleManifest: vi.fn(async () => null),
  loadSampleAudio: vi.fn(async () => null),
}))

import payload from './fixtures/twinkle42_payload.json'
import { loadSampleAudio, loadSampleManifest } from '../src/api.js'
import { buildTimeline } from '../src/synth/harmonica.js'
import {
  SAMPLE_SETS,
  flattenEvents,
  nearestEntry,
  resolvePlaybackSource,
  usePlayer,
} from '../src/composables/usePlayer.js'

const BEAT_SEC = 60 / payload.score.tempo

function makeParam(log, name) {
  return {
    value: 0,
    setValueAtTime(value, when) {
      log.push({ type: 'param', name, op: 'set', value, when })
    },
    linearRampToValueAtTime(value, when) {
      log.push({ type: 'param', name, op: 'ramp', value, when })
    },
  }
}

function installFakeAudioContext({ advancePerDecode = 0.05 } = {}) {
  const log = []
  const sources = []
  const ctx = {
    currentTime: 10,
    state: 'running',
    destination: { name: 'destination' },
    resume: vi.fn(async () => {}),
    createBufferSource() {
      const node = {
        buffer: null,
        playbackRate: makeParam(log, 'playbackRate'),
        connect(target) { return target },
        start(when) {
          node._start = when
          log.push({ type: 'source.start', when, now: ctx.currentTime })
        },
        stop(when) {
          node._stop = when
          log.push({ type: 'source.stop', when })
        },
      }
      sources.push(node)
      return node
    },
    createGain() {
      return { gain: makeParam(log, 'gain'), connect(target) { return target } }
    },
    createOscillator() {
      return {
        type: 'sine',
        frequency: makeParam(log, 'frequency'),
        connect(target) { return target },
        start(when) { log.push({ type: 'osc.start', when, now: ctx.currentTime }) },
        stop() {},
      }
    },
    createBiquadFilter() {
      return { type: 'lowpass', frequency: makeParam(log, 'filter'), connect(target) { return target } }
    },
    createBuffer(channels, length, sampleRate) {
      return { length, sampleRate, getChannelData: () => new Float32Array(length) }
    },
    async decodeAudioData() {
      log.push({ type: 'decode', now: ctx.currentTime })
      // Simulate decode cost: the old buggy loop awaited this per note *after*
      // freezing the start time, so later notes were already in the past.
      ctx.currentTime += advancePerDecode
      return { length: 4096, duration: 1, sampleRate: 44100 }
    },
  }
  const original = window.AudioContext
  window.AudioContext = vi.fn(function FakeAudioContext() { return ctx })
  return {
    ctx,
    log,
    sources,
    restore() { window.AudioContext = original },
  }
}

describe('flattenEvents', () => {
  it('keeps all 42 real starts and builds a monotonic timeline', () => {
    const notes = flattenEvents(payload.events)
    expect(notes).toHaveLength(42)
    const starts = notes.map((n) => n.start)
    expect(starts.slice(0, 5)).toEqual([0, 1, 2, 3, 4])
    expect(starts[41]).toBe(46)
    expect(starts[41]).toBeGreaterThanOrEqual(35)
    expect(new Set(starts).size).toBe(42)
    expect(starts).toEqual([...starts].sort((a, b) => a - b))
    expect(notes.map((n) => n.eventIndex)).toEqual(payload.events.map((e) => e.index))

    const times = buildTimeline(notes, payload.score.tempo, 'chromatic').map((t) => t.startSec)
    expect(times).toHaveLength(42)
    expect(times[0]).toBe(0)
    expect(times[41]).toBeCloseTo(46 * BEAT_SEC, 6)
    expect(new Set(times).size).toBe(42)
    expect(times.some((t) => t > 0)).toBe(true)
    expect(times).toEqual([...times].sort((a, b) => a - b))
  })

  it('merges ties and accepts melody notes (start/duration shape)', () => {
    const events = [
      { index: 0, kind: 'note', midi: 60, start: 0, beats: 1, tie: true },
      { index: 1, kind: 'note', midi: 60, start: 1, beats: 1, tie: false },
      { index: 2, kind: 'note', midi: 62, start: 2, duration: 1, tie: false },
      { index: 3, kind: 'rest', midi: null, start: 3, beats: 1 },
      { index: 4, kind: 'note', midi: 64, start: 4, beats: 1 },
    ]
    const notes = flattenEvents(events)
    expect(notes.map((n) => n.midi)).toEqual([60, 62, 64])
    expect(notes[0].duration).toBe(2)
    expect(notes[0].start).toBe(0)
    expect(notes[1].duration).toBe(1)
  })

  it('falls back to result.melody when events lost their start field', () => {
    const legacy = payload.events.map((ev) => {
      const copy = { ...ev }
      delete copy.start
      return copy
    })
    expect(legacy.every((ev) => !('start' in ev))).toBe(true)
    const source = resolvePlaybackSource(legacy, payload.melody)
    expect(source).toBe(payload.melody)
    const notes = flattenEvents(source)
    expect(notes[0].start).toBe(0)
    expect(notes[41].start).toBe(46)
    expect(new Set(notes.map((n) => n.start)).size).toBe(42)
  })

  it('lays out notes sequentially if neither events nor melody carry starts', () => {
    const legacy = payload.events.slice(0, 5).map((ev) => {
      const copy = { ...ev }
      delete copy.start
      return copy
    })
    const starts = flattenEvents(legacy).map((n) => n.start)
    expect(starts).toEqual([0, 1, 2, 3, 4])
  })
})

describe('nearestEntry', () => {
  it('prefers the nearest midi, then a deterministic medium velocity layer', () => {
    const manifest = {
      files: [
        { file: 'c4-soft.wav', midi: 60, velocity: 40 },
        { file: 'c4-mid.wav', midi: 60, velocity: 64 },
        { file: 'c4-loud.wav', midi: 60, velocity: 100 },
        { file: 'c5-mid.wav', midi: 72, velocity: 64 },
      ],
    }
    expect(nearestEntry(manifest, 61).file).toBe('c4-mid.wav')
    expect(nearestEntry(manifest, 77).file).toBe('c5-mid.wav')
    expect(nearestEntry({ files: [] }, 60)).toBeNull()
  })
})

describe('playSequence', () => {
  let fake

  beforeEach(() => {
    fake = installFakeAudioContext()
    loadSampleManifest.mockResolvedValue(null)
    loadSampleAudio.mockResolvedValue(null)
  })

  afterEach(() => {
    fake.restore()
    vi.clearAllMocks()
  })

  it('preloads every buffer before taking one absolute start time', async () => {
    const midis = [...new Set(payload.events.map((e) => e.midi))]
    loadSampleManifest.mockResolvedValue({
      files: midis.map((midi, i) => ({ file: `note${i}.wav`, midi })),
    })
    loadSampleAudio.mockImplementation(async () => new ArrayBuffer(8))

    const player = usePlayer()
    const ok = await player.playSequence(payload.events, {
      tempo: payload.score.tempo, variant: 'chromatic',
    })
    const whens = fake.sources.map((s) => s._start)
    player.stop()

    expect(ok).toBe(true)
    expect(fake.sources).toHaveLength(42)
    expect(new Set(whens).size).toBe(42)
    expect(whens).toEqual([...whens].sort((a, b) => a - b))
    // One clock reading after the last decode; all 42 notes are still ahead.
    expect(whens[0] - fake.ctx.currentTime).toBeCloseTo(0.12, 5)
    expect(whens[41]).toBeCloseTo(whens[0] + 46 * BEAT_SEC, 5)
    const starts = fake.log.filter((l) => l.type === 'source.start')
    expect(starts.every((l) => l.when >= l.now)).toBe(true)
    // Every decode happened before the first note was scheduled.
    const lastDecode = fake.log.map((l) => l.type).lastIndexOf('decode')
    const firstStart = fake.log.findIndex((l) => l.type === 'source.start')
    expect(lastDecode).toBeGreaterThanOrEqual(0)
    expect(lastDecode).toBeLessThan(firstStart)
    expect(fake.log.filter((l) => l.type === 'decode')).toHaveLength(midis.length)
    // 20-30ms gain release before the hard source stop avoids the click.
    const ramps = fake.log.filter(
      (l) => l.type === 'param' && l.name === 'gain' && l.op === 'ramp',
    )
    expect(ramps).toHaveLength(42)
    expect(ramps.every((l) => Math.abs(l.value - 0.0001) < 1e-9)).toBe(true)
  })

  it('schedules the synth fallback on the same absolute clock', async () => {
    loadSampleManifest.mockResolvedValue(null)
    const player = usePlayer()
    // Different variant: "chromatic" is already cached with samples by the
    // preload test above (module-level manifest/buffer caches).
    const ok = await player.playSequence(payload.events.slice(0, 3), {
      tempo: payload.score.tempo, variant: 'diatonic',
    })
    player.stop()
    expect(ok).toBe(true)
    const oscStarts = [...new Set(
      fake.log.filter((l) => l.type === 'osc.start').map((l) => l.when),
    )]
    expect(oscStarts).toHaveLength(3)
    expect(oscStarts[0]).toBeCloseTo(10.12, 5)
    expect(oscStarts[2]).toBeCloseTo(10.12 + 2 * BEAT_SEC, 5)
  })

  it('starts at the first note when the score opens with a long rest', async () => {
    loadSampleManifest.mockResolvedValue(null)
    const player = usePlayer()
    // Converted pop MIDIs often carry a several-bar intro rest (稻香 = 15.5).
    const ok = await player.playSequence([
      { index: 0, kind: 'note', midi: 60, start: 15.5, beats: 1 },
      { index: 1, kind: 'note', midi: 62, start: 16.5, beats: 1 },
    ], { tempo: 60, variant: 'tremolo' })
    player.stop()
    expect(ok).toBe(true)
    const oscStarts = [...new Set(
      fake.log.filter((l) => l.type === 'osc.start').map((l) => l.when),
    )]
    expect(oscStarts).toHaveLength(2)
    expect(oscStarts[0]).toBeCloseTo(10.12, 5)
    expect(oscStarts[1]).toBeCloseTo(11.12, 5)
  })

  it('keeps the sample-set mapping in one place', () => {
    expect(SAMPLE_SETS.chromatic).toBe('chromatic_real')
    expect(SAMPLE_SETS.diatonic).toBe('diatonic_C')
    expect(SAMPLE_SETS.tremolo).toBe('tremolo_C')
  })
})
