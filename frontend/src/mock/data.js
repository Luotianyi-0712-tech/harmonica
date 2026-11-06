/** Deterministic mock payloads for M5 (M4 API not deployed yet).
 *
 * Everything returned here follows docs/v2/contracts.md §4/§5 closely enough
 * for the UI to be developed and manually validated. It is clearly marked
 * with `mock: true` so the workbench can show a "演示数据" banner.
 */

const DEGREE_ACC = {
  0: ['1', ''], 1: ['2', 'b'], 2: ['2', ''], 3: ['3', 'b'],
  4: ['3', ''], 5: ['4', ''], 6: ['4', '#'], 7: ['5', ''],
  8: ['6', 'b'], 9: ['6', ''], 10: ['7', 'b'], 11: ['7', ''],
}

const KEY_BY_FIFTHS = {
  '-7': 'Cb', '-6': 'Gb', '-5': 'Db', '-4': 'Ab', '-3': 'Eb', '-2': 'Bb',
  '-1': 'F', 0: 'C', 1: 'G', 2: 'D', 3: 'A', 4: 'E', 5: 'B', 6: 'F#', 7: 'C#',
}

const PC_BY_FIFTHS = {
  '-7': 11, '-6': 6, '-5': 1, '-4': 8, '-3': 3, '-2': 10,
  '-1': 5, 0: 0, 1: 7, 2: 2, 3: 9, 4: 4, 5: 11, 6: 6, 7: 1,
}

const FIFTHS_BY_KEY = {
  C: 0, G: 1, D: 2, A: 3, E: 4, B: 5, 'F#': 6, 'C#': 7,
  F: -1, Bb: -2, Eb: -3, Ab: -4, Db: -5, Gb: -6, Cb: -7,
}

const FIFTHS_BY_PC = {
  0: 0, 1: -5, 2: 2, 3: -3, 4: 4, 5: -1, 6: 6, 7: 1, 8: -4, 9: 3, 10: -2, 11: 5,
}

const BACKEND_LABEL = { chromatic: '半音阶', diatonic: '十孔', tremolo: '复音' }
const HARP_NOTE = {
  chromatic: '基准琴：12 孔 C 调半音阶',
  diatonic: '十孔 C 调（里希特），弯音 L2',
  tremolo: '复音琴（C 调，双簧片）',
}

// ---------------- readable tab tables ----------------

const CHROM = [
  [60, '1↑'], [64, '2↑'], [67, '3↑'], [72, '4↑'], [76, '5↑'], [79, '6↑'],
  [84, '7↑'], [88, '8↑'], [91, '9↑'], [96, '10↑'], [100, '11↑'], [103, '12↑'],
  [62, '1↓'], [65, '2↓'], [69, '3↓'], [71, '4↓'], [74, '5↓'], [77, '6↓'],
  [81, '7↓'], [83, '8↓'], [86, '9↓'], [89, '10↓'], [93, '11↓'], [95, '12↓'],
]

const DIA = {
  60: '1↑', 62: '1↓', 64: '2↑', 65: '2↓', 67: '3↑', 69: '3↓',
  71: '4↓', 72: '4↑', 74: '5↓', 76: '5↑', 77: '6↑', 79: '6↓',
  81: '7↓', 83: '7↑', 84: '8↑', 86: '9↓', 88: '9↑', 90: '10↓', 91: '10↑',
}

function chromaticTab(midi) {
  let m = midi
  for (let guard = 0; guard < 6; guard += 1) {
    const hit = CHROM.find(([pitch]) => pitch === m)
    if (hit) return hit[1]
    const slide = CHROM.find(([pitch]) => pitch === m - 1)
    if (slide) return `${slide[1]}滑`
    m += m < 60 ? 12 : -12
  }
  return '?'
}

function diatonicTab(midi) {
  if (DIA[midi]) return { tab: DIA[midi], substitutedMidi: null }
  // One semitone above a reachable note: substitution used by the mock for
  // review-gate demonstrations (F#4 -> G4).
  if (DIA[midi + 1]) return { tab: DIA[midi + 1], substitutedMidi: midi + 1 }
  if (DIA[midi - 1]) return { tab: DIA[midi - 1], substitutedMidi: midi - 1 }
  return { tab: null, substitutedMidi: midi }
}

export function targetTab(midi, backend) {
  if (midi == null) return { tab: null, substitutedMidi: null }
  if (backend === 'diatonic') return diatonicTab(midi)
  return { tab: chromaticTab(midi), substitutedMidi: null }
}

export function noteName(midi) {
  const names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
  return `${names[((midi % 12) + 12) % 12]}${Math.floor(midi / 12) - 1}`
}

function keyLabel(fifths) {
  const name = KEY_BY_FIFTHS[fifths] || 'C'
  const n = Math.abs(fifths)
  const acc = n === 0 ? '无升降号' : `${n}${fifths > 0 ? '#' : 'b'}`
  return `${name}（${acc}）`
}

function degreeOf(midi, tonicPc, refMidi) {
  const rel = ((midi - tonicPc) % 12 + 12) % 12
  const [degree, acc] = DEGREE_ACC[rel]
  const oct = Math.floor((midi - refMidi) / 12)
  return { degree, acc, oct }
}

function durationMarks(beats) {
  if (Math.abs(beats - Math.round(beats)) < 1e-6) {
    return '-'.repeat(Math.max(0, Math.round(beats) - 1))
  }
  if (Math.abs(beats - 1.5) < 1e-6) return '·'
  if (Math.abs(beats - 0.75) < 1e-6) return '_·'
  if (Math.abs(beats - 0.5) < 1e-6) return '_'
  if (Math.abs(beats - 0.25) < 1e-6) return '__'
  return `*${beats}`
}

function numberToken(ev) {
  if (ev.kind === 'rest') return `0${durationMarks(ev.beats)}`
  let token = `${ev.acc}${ev.degree}`
  if (ev.oct > 0) token = `【${token}】`
  else if (ev.oct < 0) token = `(${token})`
  return token + durationMarks(ev.beats)
}

function rowText(tokens, measures, restToken = '0') {
  const parts = []
  let prev = null
  const measureOf = (i) => (measures && measures[i] != null ? measures[i] : null)
  tokens.forEach((tok, i) => {
    const m = measureOf(i)
    if (prev != null && m != null && m !== prev) parts.push('|')
    parts.push(tok || restToken)
    prev = m
  })
  return parts.join(' ')
}

function escapeXml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

// ---------------- layout ----------------

const PAGE = { width: 2480, height: 3508, dpi: 300, margin: [236, 212, 236, 212] }

export function buildMockLayout(result) {
  const margin = PAGE.margin
  const contentW = PAGE.width - margin[0] - margin[2]
  const measureCount = result.score.measures.length || 4
  const measuresPerRow = 4
  const measureW = contentW / measuresPerRow
  const rowTop = 880
  const rowGap = 380
  const items = []
  const hitboxes = []

  items.push({ type: 'text', x: margin[0], y: 360, text: result.score.title || '口琴练习曲',
    size: 80, class: 'header' })
  items.push({ type: 'text', x: margin[0], y: 450, text: result.score.composer || '传统曲目',
    size: 44, class: 'meta' })
  const meta = `1=${KEY_BY_FIFTHS[result.score.fifths] || 'C'}   ${result.score.meter}   ♩=${result.score.tempo}`
  items.push({ type: 'text', x: PAGE.width - margin[2], y: 450, text: meta,
    size: 44, class: 'meta', align: 'end' })

  const byMeasure = new Map()
  for (const ev of result.events) {
    if (!byMeasure.has(ev.measure)) byMeasure.set(ev.measure, [])
    byMeasure.get(ev.measure).push(ev)
  }

  let runningBeat = 0
  for (const measure of result.score.measures) {
    const mw = measure.beats || 4
    const row = Math.floor((measure.number - 1) / measuresPerRow)
    const col = (measure.number - 1) % measuresPerRow
    const x0 = margin[0] + col * measureW
    const y = rowTop + row * rowGap
    const events = byMeasure.get(measure.number) || []
    let beat = 0
    for (const ev of events) {
      const x = x0 + 72 + (beat / mw) * (measureW - 144)
      const digity = y
      if (ev.kind === 'note') {
        if (ev.acc) {
          items.push({ type: 'text', x: x - 44, y: digity - 2, text: ev.acc,
            size: 48, class: 'acc', event_index: ev.index })
        }
        items.push({ type: 'text', x, y: digity, text: ev.degree,
          size: 76, class: 'digit', event_index: ev.index })
        for (let o = 1; o <= Math.abs(ev.oct); o += 1) {
          items.push({ type: 'dot', cx: x, cy: ev.oct > 0 ? digity - 58 - (o - 1) * 22 : digity + 52 + (o - 1) * 22,
            r: 6, class: 'octave', event_index: ev.index })
        }
        for (let u = 0; u < (ev.underlines || 0); u += 1) {
          items.push({ type: 'line', x1: x - 24, y1: digity + 20 + u * 10,
            x2: x + 24, y2: digity + 20 + u * 10, class: 'beam', width: 3,
            event_index: ev.index })
        }
        for (let d = 0; d < (ev.dashes || 0); d += 1) {
          items.push({ type: 'line', x1: x + 32 + d * 20, y1: digity - 10,
            x2: x + 46 + d * 20, y2: digity - 10, class: 'dash', width: 4,
            event_index: ev.index })
        }
        for (let d = 0; d < (ev.dots || 0); d += 1) {
          items.push({ type: 'dot', cx: x + 40, cy: digity - 12, r: 6,
            class: 'dot', event_index: ev.index })
        }
        if (ev.tie) {
          const nx = x + (mw - 144) / mw
          items.push({ type: 'arc', x1: x, y1: digity - 96, x2: nx, y2: digity - 96,
            cx: (x + nx) / 2, cy: digity - 122, class: 'tie', event_index: ev.index })
        }
      } else {
        items.push({ type: 'text', x, y: digity, text: '0',
          size: 76, class: 'digit', event_index: ev.index })
      }
      hitboxes.push({ event_index: ev.index, x: x - 38, y: digity - 96, w: 76, h: 132 })
      beat += ev.beats
    }
    items.push({ type: 'barline', x: x0 + measureW, y1: y - 120, y2: y + 92,
      style: measure.number === measureCount ? 'end' : 'single', event_index: null })
    runningBeat += mw
  }

  items.push({ type: 'text', x: PAGE.width / 2, y: PAGE.height - 150,
    text: `1 / 1`, size: 36, class: 'footer' })

  return {
    schema: 'harp-jianpu-layout/v1',
    page: PAGE,
    meta: {
      title: result.score.title, composer: result.score.composer,
      key_label: `1=${KEY_BY_FIFTHS[result.score.fifths] || 'C'}`,
      meter: result.score.meter, tempo: result.score.tempo, page: 1, pages: 1,
    },
    items,
    hitboxes,
    _running_beat: runningBeat,
  }
}

export function renderLayoutSvg(layout) {
  const body = (layout.items || []).map((item) => {
    const cls = item.class || ''
    if (item.type === 'text') {
      const anchor = item.align === 'end' || ['meta', 'footer'].includes(cls) ? 'end'
        : ['digit', 'acc'].includes(cls) ? 'middle' : 'start'
      return `<text x="${item.x}" y="${item.y}" font-size="${item.size || 36}" text-anchor="${anchor}" class="jp-${cls}">${escapeXml(item.text)}</text>`
    }
    if (item.type === 'dot') {
      return `<circle cx="${item.cx}" cy="${item.cy}" r="${item.r || 6}" class="jp-${cls}"/>`
    }
    if (item.type === 'line') {
      return `<line x1="${item.x1}" y1="${item.y1}" x2="${item.x2}" y2="${item.y2}" stroke-width="${item.width || 2}" class="jp-${cls}"/>`
    }
    if (item.type === 'arc') {
      return `<path d="M ${item.x1} ${item.y1} Q ${item.cx} ${item.cy} ${item.x2} ${item.y2}" fill="none" stroke-width="3" class="jp-${cls}"/>`
    }
    if (item.type === 'barline') {
      return `<line x1="${item.x}" y1="${item.y1}" x2="${item.x}" y2="${item.y2}" stroke-width="3" class="jp-barline"/>`
    }
    if (item.type === 'tuplet') {
      return `<text x="${item.x}" y="${item.y}" font-size="40" text-anchor="middle" class="jp-tuplet">${escapeXml(item.text)}</text>`
    }
    return ''
  }).join('')
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${layout.page.width} ${layout.page.height}" width="${layout.page.width}" height="${layout.page.height}"><rect width="100%" height="100%" fill="#ffffff"/><style>.jp-digit,.jp-acc,.jp-dash,.jp-tuplet{fill:#111827;font-family:"Noto Sans CJK SC","PingFang SC",sans-serif}.jp-header{fill:#064e3b;font-family:"Noto Sans CJK SC","PingFang SC",sans-serif;font-weight:700}.jp-meta,.jp-footer{fill:#6b7280;font-family:"Noto Sans CJK SC","PingFang SC",sans-serif}.jp-octave,.jp-dot{fill:#111827}.jp-beam,.jp-dash,.jp-barline,.jp-tie{stroke:#111827}.jp-barline{stroke:#374151}</style>${body}</svg>`
}

// ---------------- result ----------------

const BASE_PATTERN = [
  { midi: 60, beats: 1 }, { midi: 60, beats: 1 }, { midi: 67, beats: 1 }, { midi: 67, beats: 1 },
  { midi: 69, beats: 1 }, { midi: 69, beats: 1 }, { midi: 67, beats: 2 },
  { midi: 65, beats: 1 }, { midi: 65, beats: 1 }, { midi: null, beats: 1, rest: true }, { midi: 64, beats: 1 },
  { midi: 62, beats: 1 }, { midi: 62, beats: 1 }, { midi: 66, beats: 1 }, { midi: 60, beats: 1 },
]

const DEFAULT_TARGET = {
  backend: 'chromatic', harp_key: 'C', position: 1,
  bend_level: 'L2', overblow: false, transpose_semitones: 0,
}

function targetOrDefault(options = {}) {
  return { ...DEFAULT_TARGET, ...options }
}

function transposeFifths(fifths, semitones) {
  const pc = ((PC_BY_FIFTHS[fifths] ?? 0) + semitones) % 12
  return FIFTHS_BY_PC[(pc + 12) % 12]
}

export function buildMockResult({
  input = { kind: 'midi', name: 'mock-minuet.mid' },
  options = {},
  eventPattern = null,
  title = '小星星变奏',
  composer = '演示数据',
  baseFifths = 0,
} = {}) {
  const target = targetOrDefault(options)
  const userShift = Number(target.transpose_semitones || 0)
  const keyShift = PC_BY_FIFTHS[baseFifths] ?? 0
  const semitones = keyShift + userShift
  const fifths = transposeFifths(baseFifths, userShift)
  const tonicPc = PC_BY_FIFTHS[fifths] ?? 0
  const refMidi = 60 + tonicPc
  const pattern = eventPattern || BASE_PATTERN
  const events = []
  const melody = []
  const reviews = []
  let beat = 0
  let noteIndex = 0
  let restIndex = 0

  pattern.forEach((p, slot) => {
    const measure = Math.floor(beat / 4) + 1
    const beats = Number(p.beats || 1)
    const isRest = Boolean(p.rest) || p.midi == null
    const eventIndex = events.length
    if (isRest) {
      const ev = {
        index: eventIndex, event_id: `r${restIndex}`, kind: 'rest', midi: null,
        degree: '0', acc: '', oct: 0, beats, underlines: 0, dashes: 0, dots: 0,
        tie: false, tab: '0', baseline_tab: '0', flags: [], review_id: null,
        measure, start: beat, duration: beats,
      }
      events.push(ev)
      restIndex += 1
    } else {
      const midi = p.midi + semitones
      const degree = degreeOf(midi, tonicPc, refMidi)
      const baseline = chromaticTab(midi)
      const mapped = targetTab(midi, target.backend)
      const flags = []
      let reviewId = null
      if (mapped.substitutedMidi != null && mapped.substitutedMidi !== midi) {
        flags.push('substitution')
        reviewId = `rev-${noteIndex}`
        reviews.push({
          id: reviewId, kind: 'sub', measure, note_midi: mapped.substitutedMidi,
          original_midi: midi, replaced_midi: mapped.substitutedMidi,
          candidates: [mapped.substitutedMidi, midi],
          tab: mapped.tab || '',
          reason: '十孔上该半音不可直接吹出，使用相邻音替代',
          status: 'pending',
        })
      }
      if (!mapped.tab) flags.push('unresolved')
      const ev = {
        index: eventIndex, event_id: `n${noteIndex}`, kind: 'note', midi,
        degree: degree.degree, acc: degree.acc, oct: degree.oct,
        beats,
        underlines: beats < 1 ? Math.min(3, Math.round(-Math.log2(Math.max(beats, 0.125)))) : 0,
        dashes: beats >= 2 ? Math.max(0, Math.round(beats) - 1) : 0,
        dots: Math.abs(beats - 1.5) < 1e-6 || Math.abs(beats - 0.75) < 1e-6 ? 1 : 0,
        tie: false,
        tab: mapped.tab,
        baseline_tab: baseline,
        flags,
        review_id: reviewId,
        measure,
        start: beat,
        duration: beats,
      }
      events.push(ev)
      melody.push({
        index: melody.length, event_id: ev.event_id, midi,
        start: beat, duration: beats, measure, tie: false, confidence: 1,
      })
      noteIndex += 1
    }
    beat += beats
  })

  const measures = []
  for (let m = 1; m <= 4; m += 1) {
    measures.push({ number: m, start: (m - 1) * 4, beats: 4, pickup: false,
      barline: 'single', ending: 0 })
  }

  const score = {
    schema: 'harp-score/v2',
    title,
    composer,
    fifths,
    mode: 'major',
    meter: '4/4',
    tempo: 96,
    pickup_beats: 0,
    measures,
    voices: [{
      name: 'melody',
      notes: events
        .filter((e) => e.kind === 'note' || e.kind === 'rest')
        .map((e) => ({
          id: e.event_id, midi: e.midi, start: e.start ?? 0, duration: e.beats,
          measure: e.measure, voice_index: 0, tie_to_next: false,
          tie_from_prev: false, is_rest: e.kind === 'rest', confidence: 1,
          source_span: null,
        })),
    }],
    source: input,
    warnings: [],
  }

  const targetLabel = `${BACKEND_LABEL[target.backend]} · ${target.harp_key} 调${
    target.backend === 'chromatic' ? '' : ` · 第 ${target.position} 把位`}`
  const harpNote = target.backend === 'chromatic'
    ? HARP_NOTE.chromatic
    : target.backend === 'diatonic' ? HARP_NOTE.diatonic : HARP_NOTE.tremolo

  const numbers = events.map((e) => numberToken(e))
  const noteRows = events.filter((e) => e.kind === 'note')
  const tabText = [
    `#harp v2 key=${KEY_BY_FIFTHS[fifths]} mode=major meter=4/4 tempo=96 `
    + `harp=${target.backend} harpkey=${target.harp_key} pos=${target.position} `
    + `bend=${target.bend_level} ob=${target.overblow ? 1 : 0}`,
    `数字谱： ${rowText(numbers, events.map((e) => e.measure))}`,
    `口琴指法（${BACKEND_LABEL[target.backend]}）： ${rowText(
      events.map((e) => (e.kind === 'rest' ? '0' : e.tab || '?')),
      events.map((e) => e.measure))}`,
  ].join('\n')

  const result = {
    schema: 'harp-tab/v2',
    mock: true,
    _baseFifths: baseFifths,
    result_id: `sha256:mock-${fifths}-${target.backend}-${semitones}-${events.length}`,
    input,
    score,
    melody,
    target,
    events,
    layers: {
      jianpu: { ir: { schema: 'harp-jianpu-ir/v1', events }, layout: null, svg: '' },
      tab_text: tabText,
      number_text: numbers.join(' '),
      baseline_tab: noteRows.map((e) => e.baseline_tab),
    },
    fidelity: {
      pitch_exact: true,
      rhythm_exact: true,
      key_preserved: true,
      lost: [],
      octave_shifts: 0,
      substitutions: reviews.length,
      bends: 0,
      measures_checked: 4,
      measures_ok: 4,
    },
    warnings: [],
    suggestions: target.backend === 'tremolo' ? ['旋律含半音，复音琴可能需要改音'] : [],
    reviews,
    // legacy aliases (one release)
    tabs: noteRows.map((e) => e.tab),
    readable_tabs: noteRows.map((e) => e.tab),
    positions: [],
    number_tokens: numbers,
    bends: [],
    substitutions: reviews.map((r) => ({
      original_midi: r.original_midi, replaced_midi: r.replaced_midi,
      reason: 'mock', measure: r.measure,
    })),
    decompositions: [],
    key_label: keyLabel(fifths),
    harp_note: `${targetLabel} · ${harpNote}`,
    backend: target.backend,
    voice_count: 1,
    tonic_pc: tonicPc,
  }
  result.layers.jianpu.layout = buildMockLayout(result)
  result.layers.jianpu.svg = renderLayoutSvg(result.layers.jianpu.layout)
  return result
}

export function mockResultForLibrary(item, options = {}) {
  return buildMockResult({
    baseFifths: FIFTHS_BY_KEY[item.key] ?? 0,
    input: {
      kind: 'library', name: item.title, url: item.page_url || null,
      license: item.license, source: item.source, tier: item.tier,
    },
    options,
    title: item.title,
    composer: item.composer,
  })
}
