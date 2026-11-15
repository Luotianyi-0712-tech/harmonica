/** Playback: prefer the real harmonica sample sets, synth as fallback.
 *
 * - Samples: /samples/<set>/manifest.json + nearest-note playbackRate (M5 §4.5)
 * - Fallback: synth/harmonica.js (existing, pure Web Audio)
 * - tempo comes from the score; metronome, tie merging and highlight ticks are
 *   handled here so components stay dumb.
 *
 * P0 regression notes:
 * - `result.events` used to omit `start`, so flattenEvents fell back to 0 and
 *   every note played at the same instant (a hum instead of a melody). Events
 *   now carry `start`; `resolvePlaybackSource` additionally falls back to the
 *   always-correct `result.melody` if a legacy payload lacks it.
 * - All sample buffers for a take are preloaded before the absolute
 *   AudioContext start time is taken. Scheduling while awaiting decodes pushed
 *   later notes into the past, so Web Audio fired them immediately.
 */

import { computed, ref } from 'vue'
import { buildTimeline, scheduleClick, scheduleNote } from '../synth/harmonica.js'
import { loadSampleAudio, loadSampleManifest } from '../api.js'

/** Single source of truth for sample-set names. Swapping the chromatic set to
 *  a new recording only needs a change here (e.g. 'chromatic_C' ->
 *  'chromatic_real'). */
export const SAMPLE_SETS = {
  chromatic: 'chromatic_real',
  diatonic: 'diatonic_C',
  tremolo: 'tremolo_C',
}

const START_LEAD_SEC = 0.12
const RELEASE_SEC = 0.03

const manifestCache = new Map()
const bufferCache = new Map()

function midiFrequency(midi) {
  return 440 * 2 ** ((midi - 69) / 12)
}

function eventStart(ev) {
  for (const key of ['start', 'startBeat', 'start_beat']) {
    const raw = ev?.[key]
    if (raw == null || raw === '') continue
    const value = Number(raw)
    if (Number.isFinite(value)) return value
  }
  return null
}

function eventDuration(ev) {
  for (const key of ['beats', 'duration', 'dur']) {
    const raw = ev?.[key]
    if (raw == null || raw === '') continue
    const value = Number(raw)
    if (Number.isFinite(value) && value > 0) return value
  }
  return 1
}

function velocityValue(entry) {
  for (const key of ['velocity', 'vel', 'dynamic', 'layer']) {
    const raw = entry?.[key]
    if (raw == null || raw === '') continue
    const value = Number(raw)
    if (Number.isFinite(value)) return value
  }
  return null
}

/** Deterministic medium-velocity pick: nearest midi first, then the median
 *  velocity layer (never random, so playback and tests stay reproducible). */
function pickVelocityLayer(candidates) {
  const layered = candidates.filter((entry) => velocityValue(entry) != null)
  if (!layered.length) return candidates[0]
  if (layered.length === 1) return layered[0]
  const levels = [...new Set(layered.map(velocityValue))].sort((a, b) => a - b)
  const median = levels[(levels.length - 1) >> 1]
  return layered
    .filter((entry) => velocityValue(entry) === median)
    .sort((a, b) => String(a.file).localeCompare(String(b.file)))[0]
}

export function nearestEntry(manifest, midi) {
  const files = (manifest?.files || []).filter(
    (f) => f && f.file && Number.isFinite(Number(f.midi)),
  )
  if (!files.length) return null
  const target = Number(midi)
  if (!Number.isFinite(target)) return null
  let bestDistance = Infinity
  for (const file of files) {
    const distance = Math.abs(Number(file.midi) - target)
    if (distance < bestDistance) bestDistance = distance
  }
  const candidates = files.filter(
    (file) => Math.abs(Number(file.midi) - target) === bestDistance,
  )
  return candidates.length === 1 ? candidates[0] : pickVelocityLayer(candidates)
}

/** events/melody -> [{midi, start, duration, eventIndex, tieToNext}] in beats.
 *
 * Accepts either `result.events` (`start` + `beats`, `tie`) or `result.melody`
 * (`start` + `duration`, `tie`). When a payload omits `start` entirely (legacy
 * backend), notes are laid out sequentially instead of collapsing onto 0.
 */
export function flattenEvents(events) {
  const list = []
  let cursor = 0
  let position = 0
  for (const ev of events || []) {
    const index = position
    position += 1
    if (!ev) continue
    const duration = eventDuration(ev)
    const explicitStart = eventStart(ev)
    if (ev.kind === 'rest' || ev.midi == null) {
      cursor = Math.max(cursor, (explicitStart == null ? cursor : explicitStart) + duration)
      continue
    }
    const start = explicitStart == null ? cursor : explicitStart
    const midi = Number(ev.midi)
    const tieToNext = Boolean(ev.tie ?? ev.tie_to_next)
    const prev = list[list.length - 1]
    if (prev && prev.midi === midi && prev.tieToNext) {
      prev.duration += duration
      prev.tieToNext = tieToNext
      cursor = Math.max(cursor, start + duration)
      continue
    }
    list.push({
      midi,
      start,
      duration,
      eventIndex: ev.index ?? ev.event_index ?? index,
      tieToNext,
    })
    cursor = Math.max(cursor, start + duration)
  }
  return list
}

function hasExplicitStarts(events) {
  const notes = (events || []).filter((ev) => ev && ev.kind !== 'rest' && ev.midi != null)
  return notes.length > 0 && notes.every((ev) => eventStart(ev) != null)
}

/** Choose the playback source: fixed events first, melody as the safety net. */
export function resolvePlaybackSource(events, melody = null) {
  if (Array.isArray(events) && hasExplicitStarts(events)) return events
  if (Array.isArray(melody) && melody.length) return melody
  return Array.isArray(events) ? events : []
}

export function usePlayer() {
  const playing = ref(false)
  const currentIndex = ref(-1)
  const tempo = ref(96)
  const metronome = ref(false)
  const samplerStatus = ref('idle')
  const samplerSet = ref('')
  const ctx = ref(null)
  const error = ref(null)

  let timer = null
  let tickTimers = []
  let sources = []
  let runToken = 0
  const startedAt = ref(0)
  const offset = ref(0)

  let manifest = null
  let variant = 'chromatic'

  function ensureContext() {
    if (typeof window === 'undefined') return null
    const Ctor = window.AudioContext || window.webkitAudioContext
    if (!Ctor) {
      samplerStatus.value = 'unavailable'
      return null
    }
    if (!ctx.value) ctx.value = new Ctor()
    if (ctx.value.state === 'suspended') ctx.value.resume()
    return ctx.value
  }

  async function prepare(nextVariant = 'chromatic') {
    variant = nextVariant
    const setName = SAMPLE_SETS[nextVariant] || SAMPLE_SETS.chromatic
    if (samplerStatus.value === 'loading' && samplerSet.value === setName) return
    samplerSet.value = setName
    if (manifestCache.has(setName)) {
      manifest = manifestCache.get(setName)
      samplerStatus.value = manifest ? 'ready' : 'synth'
      return
    }
    samplerStatus.value = 'loading'
    const loaded = await loadSampleManifest(setName)
    manifestCache.set(setName, loaded)
    manifest = loaded
    samplerStatus.value = loaded ? 'ready' : 'synth'
  }

  /** Decode one sample file; the promise itself is cached so concurrent asks
   *  for the same file do not refetch it. */
  async function ensureBuffer(entry) {
    if (!entry?.file) return null
    const context = ctx.value
    if (!context) return null
    const setName = samplerSet.value
    const key = `${setName}/${entry.file}`
    if (bufferCache.has(key)) return bufferCache.get(key)
    const pending = (async () => {
      const audio = await loadSampleAudio(`/samples/${setName}/${entry.file}`)
      if (!audio) return null
      const buffer = await context.decodeAudioData(audio.slice(0))
      if (!buffer || !buffer.length) return null
      return buffer
    })()
    bufferCache.set(key, pending)
    try {
      const buffer = await pending
      if (!buffer) bufferCache.delete(key)
      return buffer
    } catch (_) {
      bufferCache.delete(key)
      return null
    }
  }

  /** Load every buffer this take will use before any start time is chosen. */
  async function preloadSampleBuffers(timeline) {
    const samples = new Map()
    if (!manifest) return samples
    const entries = new Map()
    for (const item of timeline) {
      if (entries.has(item.midi)) continue
      const entry = nearestEntry(manifest, item.midi)
      if (entry) entries.set(item.midi, entry)
    }
    await Promise.all([...entries.entries()].map(async ([midi, entry]) => {
      const buffer = await ensureBuffer(entry).catch(() => null)
      if (buffer) samples.set(midi, { buffer, entry })
    }))
    return samples
  }

  function clearTimers() {
    if (timer) clearTimeout(timer)
    timer = null
    tickTimers.forEach((t) => clearTimeout(t))
    tickTimers = []
  }

  function stopSources() {
    sources.forEach((s) => {
      try { s.stop() } catch (_) { /* already stopped */ }
    })
    sources = []
  }

  function cleanupPlayback() {
    clearTimers()
    stopSources()
    playing.value = false
    currentIndex.value = -1
    offset.value = 0
  }

  function stop() {
    runToken += 1
    cleanupPlayback()
  }

  async function playSequence(events, {
    tempo: bpm = 96, variant: timbre = 'chromatic', onTick = null, melody = null,
  } = {}) {
    stop()
    const context = ensureContext()
    if (!context) return false
    const token = runToken
    tempo.value = Math.max(40, Math.min(200, Number(bpm) || 96))
    playing.value = true
    currentIndex.value = -1
    offset.value = 0
    error.value = null

    try {
      await prepare(timbre)
      if (token !== runToken) return false
      const notes = flattenEvents(resolvePlaybackSource(events, melody))
      if (!notes.length) {
        playing.value = false
        return false
      }
      const beatSec = 60 / tempo.value
      const timeline = buildTimeline(notes, tempo.value, timbre)
      // Converted pop MIDIs often open with several bars of rest (稻香 starts
      // around beat 15.5), so "播放整曲" would sit silent for >10s. Start
      // playback at the first note; the score itself keeps its rests.
      const leadIn = timeline.length ? Math.max(0, timeline[0].startSec) : 0
      if (leadIn > 0) {
        for (const item of timeline) item.startSec = Math.max(0, item.startSec - leadIn)
      }
      // P0: preload first, then take the clock once. Sampling and synth below
      // share `start` so both paths agree on the same absolute time base.
      const samples = await preloadSampleBuffers(timeline)
      if (token !== runToken) return false
      const start = context.currentTime + START_LEAD_SEC
      startedAt.value = start

      const last = timeline[timeline.length - 1]
      const total = last.startSec + last.durSec

      // Schedule metronome clicks for every beat in the span.
      if (metronome.value) {
        for (let t = 0; t < total + 0.05; t += beatSec) {
          scheduleClick(context, start + t)
        }
      }

      for (const item of timeline) {
        const at = start + item.startSec
        const sample = samples.get(item.midi)
        if (sample) {
          const release = Math.min(RELEASE_SEC, Math.max(0.02, item.durSec * 0.1))
          const stopAt = at + item.durSec
          const src = context.createBufferSource()
          src.buffer = sample.buffer
          src.playbackRate.value = Math.max(
            0.5,
            Math.min(2, midiFrequency(item.midi) / midiFrequency(sample.entry.midi)),
          )
          const gain = context.createGain()
          gain.gain.setValueAtTime(0.85, at)
          gain.gain.setValueAtTime(0.85, Math.max(at, stopAt - release))
          gain.gain.linearRampToValueAtTime(0.0001, stopAt)
          src.connect(gain).connect(context.destination)
          src.start(at)
          src.stop(stopAt + 0.02)
          sources.push(src)
        } else {
          scheduleNote(context, {
            midi: item.midi, at, durSec: item.durSec, variant: timbre,
          })
        }
        tickTimers.push(setTimeout(() => {
          currentIndex.value = item.eventIndex
          if (onTick) onTick(item.eventIndex)
        }, Math.max(0, (item.startSec + START_LEAD_SEC) * 1000)))
      }
      timer = setTimeout(() => {
        cleanupPlayback()
        if (onTick) onTick(-1)
      }, (total + START_LEAD_SEC + 0.25) * 1000)
      return true
    } catch (err) {
      if (token === runToken) {
        stop()
        error.value = err?.message || '播放失败'
      }
      throw err
    }
  }

  function playNote(midi, timbre = 'chromatic') {
    const context = ensureContext()
    if (!context) return
    scheduleNote(context, { midi, startSec: 0, durSec: 0.7, variant: timbre })
  }

  function setTempo(bpm) {
    tempo.value = Math.max(40, Math.min(200, Number(bpm) || 96))
  }

  /** Seek is intentionally not implemented in M5; expose a stable no-op so the
   *  PlaybackBar can grow into it without changing its contract. */
  function seek() {
    return false
  }

  const usingSamples = computed(() => samplerStatus.value === 'ready')

  return {
    playing, currentIndex, tempo, metronome, samplerStatus, samplerSet, error,
    usingSamples, ctx, playSequence, playNote, stop, prepare, setTempo, seek,
  }
}
