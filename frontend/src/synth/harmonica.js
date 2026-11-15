/** Harmonica timbre synthesis (pure logic + Web Audio scheduling). */

export const VARIANTS = {
  'ten-hole': {
    wave: 'sawtooth', attack: 0.008, decay: 0.22, sustainLevel: 0.35,
    vibratoHz: 5.5, noise: 0.14, lowpass: 2400,
  },
  chromatic: {
    wave: 'sawtooth', attack: 0.006, decay: 0.28, sustainLevel: 0.42,
    vibratoHz: 6.0, noise: 0.08, lowpass: 3200,
  },
}

/** melody: [{midi,start,duration}] (beats) -> timeline in seconds. */
export function buildTimeline(melody, tempo = 96, variant = 'chromatic') {
  const beat = 60 / tempo
  return (melody || []).map((n) => ({
    midi: n.midi,
    startSec: n.start * beat,
    durSec: Math.max(0.15, n.duration * beat),
    variant,
  }))
}

/** Frequency of a MIDI note (equal temperament, A4=440). */
export function midiToFreq(midi) {
  return 440 * Math.pow(2, (midi - 69) / 12)
}

/** Envelope curve as [time, gain] points for a note of given duration. */
export function envelopePoints(duration, variant = 'chromatic') {
  const v = VARIANTS[variant] || VARIANTS.chromatic
  const a = v.attack
  const d = v.decay
  const tail = 0.06
  return [
    [0, 0],
    [a, 1],
    [a + d, v.sustainLevel],
    [Math.max(a + d + 0.05, duration * 0.9), v.sustainLevel * 0.8],
    [Math.max(duration, a + d), 0],
    [duration + tail, 0],
  ]
}

let noiseBuffer = null

function getNoise(ctx) {
  if (!noiseBuffer || noiseBuffer.length !== ctx.sampleRate) {
    noiseBuffer = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate)
    const data = noiseBuffer.getChannelData(0)
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1
  }
  return noiseBuffer
}

const RELEASE_SEC = 0.03

/** Schedule a single note on an AudioContext (browser only).
 *
 * `evt.at` is an absolute AudioContext timestamp. Sample playback schedules
 * against the same clock, so both paths must pass it in and never add the
 * current time themselves. When `at` is omitted (e.g. one-note preview) the
 * legacy `currentTime + startSec` behaviour is kept.
 *
 * Every note gets a ~30ms gain release before it stops to avoid the click that
 * a hard `stop()` at the note boundary would produce.
 */
export function scheduleNote(ctx, evt) {
  const v = VARIANTS[evt.variant] || VARIANTS.chromatic
  const durSec = Math.max(0.05, Number(evt.durSec) || 0.2)
  const t0 = Number.isFinite(Number(evt.at)) ? Number(evt.at) : ctx.currentTime + (Number(evt.startSec) || 0)
  const release = Math.min(RELEASE_SEC, durSec * 0.25)
  const body = Math.max(0.01, durSec - release)
  const osc = ctx.createOscillator()
  osc.type = v.wave
  osc.frequency.value = midiToFreq(evt.midi)
  const gain = ctx.createGain()
  const points = envelopePoints(body, evt.variant).filter(([t]) => t < body)
  points.forEach(([t, g]) => gain.gain.setValueAtTime(g, t0 + t))
  const lastGain = points.length ? points[points.length - 1][1] : v.sustainLevel * 0.8
  gain.gain.setValueAtTime(lastGain, t0 + body)
  gain.gain.linearRampToValueAtTime(0.0001, t0 + durSec)
  const filter = ctx.createBiquadFilter()
  filter.type = 'lowpass'
  filter.frequency.value = v.lowpass
  osc.connect(filter).connect(gain).connect(ctx.destination)
  const stopAt = t0 + durSec
  if (v.vibratoHz > 0) {
    const lfo = ctx.createOscillator()
    lfo.frequency.value = v.vibratoHz
    const lfoGain = ctx.createGain()
    lfoGain.gain.value = 3
    lfo.connect(lfoGain).connect(osc.frequency)
    lfo.start(t0)
    lfo.stop(stopAt + 0.02)
  }
  if (v.noise > 0) {
    const src = ctx.createBufferSource()
    src.buffer = getNoise(ctx)
    const nGain = ctx.createGain()
    nGain.gain.setValueAtTime(v.noise, t0)
    nGain.gain.setValueAtTime(v.noise, t0 + body)
    nGain.gain.linearRampToValueAtTime(0.0001, stopAt)
    const nFilter = ctx.createBiquadFilter()
    nFilter.type = 'bandpass'
    nFilter.frequency.value = midiToFreq(evt.midi) * 2
    src.connect(nFilter).connect(nGain).connect(ctx.destination)
    src.start(t0)
    src.stop(stopAt)
  }
  osc.start(t0)
  osc.stop(stopAt + 0.02)
}

/** Metronome click at the given time. */
export function scheduleClick(ctx, t) {
  const osc = ctx.createOscillator()
  osc.type = 'square'
  osc.frequency.value = 1600
  const gain = ctx.createGain()
  gain.gain.setValueAtTime(0.12, t)
  gain.gain.setValueAtTime(0, t + 0.03)
  osc.connect(gain).connect(ctx.destination)
  osc.start(t)
  osc.stop(t + 0.05)
}
