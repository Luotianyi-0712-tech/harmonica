/** Shared fixtures for M5 component/composable tests. */
import { TARGET_DEFAULTS } from '../src/constants.js'

export function makeResult({
  title = '测试曲', fifths = 0, reviews = [], events = null, target = {},
  mock = true,
} = {}) {
  const evs = events || [
    { index: 0, event_id: 'n0', kind: 'note', midi: 60, degree: '1', acc: '', oct: 0,
      beats: 1, underlines: 0, dashes: 0, dots: 0, tie: false, tab: '1↑',
      baseline_tab: '1↑', flags: [], review_id: null, measure: 1 },
    { index: 1, event_id: 'n1', kind: 'note', midi: 62, degree: '2', acc: '', oct: 0,
      beats: 1, underlines: 0, dashes: 0, dots: 0, tie: false, tab: '1↓',
      baseline_tab: '1↓', flags: [], review_id: null, measure: 1 },
  ]
  return {
    schema: 'harp-tab/v2',
    mock,
    result_id: `sha256:test-${title}`,
    input: { kind: 'midi', name: `${title}.mid`, url: null, license: null },
    score: {
      schema: 'harp-score/v2', title, composer: '测试作曲家', fifths, mode: 'major',
      meter: '4/4', tempo: 96, pickup_beats: 0,
      measures: [{ number: 1, start: 0, beats: 4, pickup: false, barline: 'single', ending: 0 }],
      voices: [{ name: 'melody', notes: [] }],
      source: { kind: 'midi', name: `${title}.mid` }, warnings: [],
    },
    melody: evs.filter((e) => e.kind === 'note').map((e) => ({
      index: e.index, event_id: e.event_id, midi: e.midi, start: 0,
      duration: e.beats, measure: e.measure, tie: false, confidence: 1,
    })),
    target: { ...TARGET_DEFAULTS, ...target },
    events: evs,
    layers: {
      jianpu: {
        ir: { events: evs },
        layout: {
          schema: 'harp-jianpu-layout/v1',
          page: { width: 2480, height: 3508, dpi: 300, margin: [236, 212, 236, 212] },
          meta: { title, key_label: '1=C', meter: '4/4', tempo: 96, page: 1, pages: 1 },
          items: evs.map((e, i) => ({ type: 'text', x: 300 + i * 120, y: 700, text: e.degree,
            size: 64, class: 'digit', event_index: e.index })),
          hitboxes: evs.map((e, i) => ({ event_index: e.index, x: 280 + i * 120, y: 640, w: 80, h: 100 })),
        },
        svg: '<svg xmlns="http://www.w3.org/2000/svg"></svg>',
      },
      tab_text: '#harp v2 key=C\n数字谱： 1 2\n口琴指法（半音阶）： 1↑ 1↓',
      number_text: '1 2',
      baseline_tab: evs.map((e) => e.baseline_tab),
    },
    fidelity: {
      pitch_exact: true, rhythm_exact: true, key_preserved: true, lost: [],
      octave_shifts: 0, substitutions: 0, bends: 0, measures_checked: 1, measures_ok: 1,
    },
    warnings: [], suggestions: [], reviews,
    key_label: 'C（无升降号）', harp_note: '基准琴：12 孔 C 调半音阶',
    backend: 'chromatic', voice_count: 1, tonic_pc: 0,
  }
}

export function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}
