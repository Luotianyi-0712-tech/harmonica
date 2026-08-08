import { ref } from 'vue'
import { buildTimeline, scheduleClick, scheduleNote } from './harmonica.js'

/** Playback controller: single-note preview + sequence playback. */
export function usePlayer() {
  const ctx = ref(null)
  const playing = ref(false)
  const currentIndex = ref(-1)
  const tempo = ref(96)
  const metronome = ref(false)
  let timer = null
  let seq = null

  function ensureCtx() {
    if (!ctx.value) ctx.value = new AudioContext()
    if (ctx.value.state === 'suspended') ctx.value.resume()
    return ctx.value
  }

  function playNote(midi, variant = 'chromatic') {
    const c = ensureCtx()
    scheduleNote(c, { midi, startSec: 0, durSec: 0.8, variant })
  }

  function playSequence(melody, variant = 'chromatic', onTick = null) {
    stop()
    const c = ensureCtx()
    seq = buildTimeline(melody, tempo.value, variant)
    playing.value = true
    currentIndex.value = -1
    const beatsPerClick = metronome.value ? 1 : 0
    const start = c.currentTime + 0.1
    for (let i = 0; i < seq.length; i++) {
      const evt = seq[i]
      const t = start + evt.startSec
      const to = setTimeout(() => {
        scheduleNote(c, evt)
        currentIndex.value = i
        if (onTick) onTick(i)
      }, (evt.startSec * 1000) - 40)
      if (beatsPerClick > 0) {
        scheduleClick(c, t)
        i += beatsPerClick - 1
      }
    }
    const total = (seq.length ? seq[seq.length - 1].startSec + seq[seq.length - 1].durSec : 0) + 0.3
    timer = setTimeout(() => {
      playing.value = false
      currentIndex.value = -1
      if (onTick) onTick(-1)
    }, total * 1000)
  }

  function stop() {
    if (timer) clearTimeout(timer)
    timer = null
    seq = null
    playing.value = false
    currentIndex.value = -1
  }

  return { ctx, playing, currentIndex, tempo, metronome, playNote, playSequence, stop }
}
