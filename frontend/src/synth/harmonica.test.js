import { describe, expect, it } from 'vitest'
import { buildTimeline, envelopePoints, midiToFreq } from './harmonica.js'

const melody = [
  { midi: 60, start: 0, duration: 1 },
  { midi: 62, start: 1, duration: 2 },
]

describe('buildTimeline', () => {
  it('converts beats to seconds at tempo', () => {
    const tl = buildTimeline(melody, 120)
    expect(tl[0].startSec).toBe(0)
    expect(tl[0].durSec).toBeCloseTo(0.5)
    expect(tl[1].startSec).toBeCloseTo(0.5)
    expect(tl[1].durSec).toBeCloseTo(1)
  })

  it('respects variant and floor duration', () => {
    const tl = buildTimeline([{ midi: 60, start: 0, duration: 0.1 }], 96, 'ten-hole')
    expect(tl[0].variant).toBe('ten-hole')
    expect(tl[0].durSec).toBeGreaterThanOrEqual(0.15)
  })
})

describe('envelopePoints', () => {
  it('starts silent and ends silent', () => {
    const pts = envelopePoints(1.0)
    expect(pts[0][1]).toBe(0)
    expect(pts[pts.length - 1][1]).toBe(0)
  })

  it('peaks at 1 after attack', () => {
    const pts = envelopePoints(1.0, 'ten-hole')
    expect(pts[1][1]).toBe(1)
  })

  it('ten-hole is darker than chromatic', () => {
    expect(envelopePoints(1, 'ten-hole')[2][1]).toBeLessThan(envelopePoints(1, 'chromatic')[2][1])
  })
})

describe('midiToFreq', () => {
  it('A4 = 440', () => {
    expect(midiToFreq(69)).toBeCloseTo(440)
  })
  it('C4 = 261.63', () => {
    expect(midiToFreq(60)).toBeCloseTo(261.63, 1)
  })
})
