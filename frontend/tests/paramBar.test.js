import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ParamBar from '../src/components/ParamBar.vue'

const baseOptions = {
  backend: 'chromatic',
  harp_key: 'C',
  position: 1,
  bend_level: 'L2',
  overblow: false,
  transpose_semitones: 0,
  chosen_voice: -1,
}

function mountBar(props = {}) {
  return mount(ParamBar, {
    props: {
      options: { ...baseOptions, ...(props.options || {}) },
      voices: props.voices || [],
      ...(props.voiceHints ? { voiceHints: props.voiceHints } : {}),
      ...(props.disabled ? { disabled: props.disabled } : {}),
    },
  })
}

function optionTexts(wrapper) {
  return wrapper.find('[data-testid="param-voice"]').findAll('option').map((o) => o.text())
}

function optionValues(wrapper) {
  return wrapper.find('[data-testid="param-voice"]').findAll('option').map((o) => o.element.value)
}

describe('ParamBar melody voice picker (M6)', () => {
  it('sorts voices by score and marks the auto pick', () => {
    const wrapper = mountBar({
      voices: [{ name: 'B' }, { name: 'A' }, { name: 'C' }],
      voiceHints: [
        { score: 1.0, labels: [] },
        { score: 5.0, labels: [] },
        { score: 3.0, labels: ['bass'] },
      ],
    })
    const texts = optionTexts(wrapper)
    expect(texts[0]).toContain('自动')
    // A (5.0) first, then C (3.0), then B (1.0); values stay the original indices
    expect(texts[1]).toContain('A')
    expect(texts[1]).toContain('自动')
    expect(texts[2]).toContain('C')
    expect(texts[2]).toContain('低音')
    expect(texts[3]).toContain('B')
    expect(optionValues(wrapper)).toEqual(['-1', '1', '2', '0'])
  })

  it('derives labels and order locally when no hints are given', () => {
    const voices = [
      { name: 'Mallet Percussion', notes: [{ midi: 89, start: 0, duration: 0.5 }] },
      { name: 'Flute 1', notes: [{ midi: 70, start: 0, duration: 1 }] },
      { name: 'Bass Guitar', notes: [{ midi: 36, start: 0, duration: 1 }] },
    ]
    const texts = optionTexts(mountBar({ voices }))
    expect(texts[1]).toContain('Flute 1')
    expect(texts.some((t) => t.includes('打击乐'))).toBe(true)
    expect(texts.some((t) => t.includes('低音'))).toBe(true)
  })

  it('marks chord beds as accompaniment', () => {
    const chord = []
    for (let i = 0; i < 8; i += 1) {
      for (const m of [48, 52, 55]) chord.push({ midi: m, start: i, duration: 1 })
    }
    const melody = Array.from({ length: 8 }, (_, i) => ({ midi: 72 + (i % 3), start: i, duration: 1 }))
    const voices = [
      { name: 'Piano Left', notes: chord },
      { name: 'Melody', notes: melody },
    ]
    const hints = voices.map(() => ({}))
    const texts = optionTexts(mountBar({ voices, voiceHints: hints }))
    expect(texts.some((t) => t.includes('伴奏'))).toBe(true)
  })

  it('keeps the manual selection and emits the original voice index', async () => {
    const voices = [{ name: 'B' }, { name: 'A' }]
    const wrapper = mountBar({
      voices,
      voiceHints: [{ score: 1, labels: [] }, { score: 2, labels: [] }],
      options: { chosen_voice: 0 },
    })
    const select = wrapper.find('[data-testid="param-voice"]')
    expect(select.element.value).toBe('0')
    await select.setValue('1')
    const events = wrapper.emitted('change')
    expect(events).toBeTruthy()
    expect(events.at(-1)[0]).toEqual({ chosen_voice: 1 })
  })

  it('shows no picker for a single voice and never auto-inserts a selection', () => {
    const wrapper = mountBar({ voices: [{ name: 'Only' }] })
    expect(wrapper.find('[data-testid="param-voice"]').exists()).toBe(false)
  })
})

// The pages read `result.voice_hints` from the backend (M6 integration) and
// pass it down; the widget must then render the backend order, not its own
// approximation (those two can disagree when metadata is missing).
describe('MidiPage -> ParamBar voice hints wiring', () => {
  const applied = {
    schema: 'harp-tab/v2',
    input: { kind: 'midi', name: 'x.mid' },
    score: {
      title: 'x', fifths: 0, mode: 'major', meter: '4/4', tempo: 120,
      measures: [], voices: [
        { name: 'Mallet Percussion', notes: [{ midi: 89, start: 0, duration: 0.5 }] },
        { name: 'Flute 1', notes: [{ midi: 70, start: 0, duration: 1 }] },
      ],
    },
    voice_hints: [
      { index: 1, name: 'Flute 1', score: 6.4, labels: [], auto: true },
      { index: 0, name: 'Mallet Percussion', score: 3.2, labels: ['percussion'], auto: false },
    ],
    melody: [], events: [], target: {}, layers: {},
  }

  it('renders result.voice_hints order and labels', async () => {
    const { default: MidiPage } = await import('../src/pages/MidiPage.vue')
    const wrapper = mount(MidiPage)
    await wrapper.setProps({ appliedResult: applied })
    await new Promise((resolve) => setTimeout(resolve, 0))
    const select = wrapper.find('[data-testid="param-voice"]')
    expect(select.exists()).toBe(true)
    const texts = select.findAll('option').map((o) => o.text())
    expect(texts[0]).toContain('自动')
    expect(texts[1]).toContain('Flute 1')
    expect(texts.some((t) => t.includes('打击乐'))).toBe(true)
  })
})
