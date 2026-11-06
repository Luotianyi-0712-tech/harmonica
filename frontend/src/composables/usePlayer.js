/** Playback: prefer the real harmonica sample sets, synth as fallback.
 *
 * - Samples: /samples/<set>/manifest.json + nearest-note playbackRate (M5 §4.5)
 * - Fallback: synth/harmonica.js (existing, pure Web Audio)
 * - tempo comes from the score; metronome, tie merging and highlight ticks are
 *   handled here so components stay dumb.
 */
import { computed, ref } from 'vue'
import { buildTimeline, scheduleClick, scheduleNote } from '../synth/harmonica.js'
import { loadSampleAudio, loadSampleManifest } from '../api.js'

const SAMPLE_SET = {
  chromatic: 'chromatic_C',
  diatonic: 'diatonic_C',
  tremolo: 'tremolo_C',
}

const manifestCache = new Map()
const bufferCache = new Map()

function midiFrequency(midi) {
  return 440 * 2 ** ((midi - 69) / 12)
}

function nearestEntry(manifest, midi) {
  const files = (manifest?.files || []).filter((f) => Number.isFinite(f.midi))
  if (!files.length) return null
  return files.reduce((best, f) => (Math.abs(f.midi - midi) < Math.abs(best.midi - midi) ? f : best), files[0])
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
    if (samplerStatus.value === 'loading' && samplerSet.value === SAMPLE_SET[nextVariant]) return
    const setName = SAMPLE_SET[nextVariant] || SAMPLE_SET.chromatic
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

  async function ensureBuffer(entry) {
    const setName = samplerSet.value
    const key = `${setName}/${entry.file}`
    if (bufferCache.has(key)) return bufferCache.get(key)
    const audio = await loadSampleAudio(`/samples/${setName}/${entry.file}`)
    const context = ctx.value
    if (!audio || !context) return null
    const buffer = await context.decodeAudioData(audio.slice(0))
    bufferCache.set(key, buffer)
    return buffer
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

  function stop() {
    clearTimers()
    stopSources()
    playing.value = false
    currentIndex.value = -1
    offset.value = 0
  }

  /** events: Result.events (or melody notes). tie_to_next/tie merged. */
  function flattenEvents(events) {
    const list = []
    for (const ev of events || []) {
      if (ev.kind === 'rest' || ev.midi == null) continue
      const prev = list[list.length - 1]
      if (prev && prev.midi === ev.midi && prev.tieToNext) {
        prev.duration += Number(ev.beats ?? ev.duration ?? 1)
        prev.tieToNext = Boolean(ev.tie)
        continue
      }
      list.push({
        midi: ev.midi,
        start: Number(ev.start ?? ev.startBeat ?? 0),
        duration: Number(ev.beats ?? ev.duration ?? 1),
        eventIndex: ev.index ?? ev.event_index ?? 0,
        tieToNext: Boolean(ev.tie ?? ev.tie_to_next),
      })
    }
    return list
  }

  async function playSequence(events, {
    tempo: bpm = 96, variant: timbre = 'chromatic', onTick = null,
  } = {}) {
    stop()
    const context = ensureContext()
    if (!context) return false
    tempo.value = Number(bpm) || 96
    await prepare(timbre)
    const melody = flattenEvents(events)
    if (!melody.length) return false
    const beatSec = 60 / tempo.value
    const timeline = buildTimeline(melody, tempo.value, timbre)
    const start = context.currentTime + 0.12
    playing.value = true
    offset.value = 0
    startedAt.value = start
    error.value = null

    // Schedule metronome clicks for every beat in the span.
    const total = timeline.length ? timeline[timeline.length - 1].startSec
      + timeline[timeline.length - 1].durSec : 0
    if (metronome.value) {
      for (let t = 0; t < total + 0.05; t += beatSec) scheduleClick(context, start + t)
    }

    for (const item of timeline) {
      const at = start + item.startSec
      const buffer = manifest ? await ensureBuffer(nearestEntry(manifest, item.midi)).catch(() => null) : null
      if (buffer) {
        const entry = nearestEntry(manifest, item.midi)
        const ratio = midiFrequency(item.midi) / midiFrequency(entry.midi)
        const src = context.createBufferSource()
        src.buffer = buffer
        src.playbackRate.value = Math.max(0.5, Math.min(2, ratio))
        const gain = context.createGain()
        gain.gain.value = 0.85
        src.connect(gain).connect(context.destination)
        src.start(at)
        src.stop(at + item.durSec)
        sources.push(src)
      } else {
        scheduleNote(context, { midi: item.midi, startSec: item.startSec + 0.12, durSec: item.durSec, variant: timbre })
      }
      tickTimers.push(setTimeout(() => {
        currentIndex.value = item.eventIndex
        if (onTick) onTick(item.eventIndex)
      }, Math.max(0, item.startSec * 1000 + 20)))
    }
    timer = setTimeout(() => {
      playing.value = false
      currentIndex.value = -1
      if (onTick) onTick(-1)
    }, (total + 0.25) * 1000)
    return true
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
