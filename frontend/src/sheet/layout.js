/** Sheet layout: convert API result into a renderable note-cell list (pure). */
export function buildSheet(result) {
  const bendTabs = new Set((result.bends || []).map((b) => b.tab))
  const shiftMeasures = new Set(
    (result.decompositions || [])
      .filter((d) => d.action === 'octave_shift')
      .map((d) => d.measure),
  )
  const names = result.note_names || []
  const tabs = result.tabs || []
  const numbers = result.number_tokens || []
  const cells = []
  const seenBend = new Set()
  const seenSub = new Set()
  const seenShift = new Set()
  const melody = result.melody || []
  for (let i = 0; i < tabs.length; i++) {
    const meta = parseTabMeta(tabs[i])
    const midi = melody[i] ? melody[i].midi : null
    let highlight = null
    if (tabs[i] && bendTabs.has(tabs[i]) && !seenBend.has(tabs[i])) {
      highlight = 'bend'
      seenBend.add(tabs[i])
    } else if (midi != null
               && (result.substitutions || []).some((s) => s.replaced_midi === midi)
               && !seenSub.has(midi)) {
      highlight = 'sub'
      seenSub.add(midi)
    } else if (melody[i] && shiftMeasures.has(melody[i].measure) && !seenShift.has(melody[i].measure)) {
      highlight = 'shift'
      seenShift.add(melody[i].measure)
    }
    cells.push({
      index: i,
      name: names[i] || '',
      number: numbers[i] || '',
      tab: tabs[i] || '?',
      midi,
      breath: meta.breath,
      bend: meta.bend,
      slide: meta.slide,
      highlight,
      start: melody[i] ? melody[i].start : 0,
      duration: melody[i] ? melody[i].duration : 1,
      measure: melody[i] ? melody[i].measure : 0,
    })
  }
  return {
    cells,
    chords: (result.chord_labels || []).map(([start, label]) => ({ start, label })),
    keyLabel: result.key_label || '',
    harpNote: result.harp_note || '',
  }
}

export function parseTabMeta(tab) {
  if (!tab) return { breath: null, bend: 0, slide: false }
  const m = tab.match(/^(\d+)([bBdD])(s?)(?:-(\d))?$/)
  if (!m) return { breath: tab.startsWith('OB') ? 'ob' : null, bend: 0, slide: false }
  const [, , breath, slide, bend] = m
  return {
    breath: breath === 'b' || breath === 'B' ? 'blow' : 'draw',
    bend: bend ? Number(bend) : 0,
    slide: slide === 's',
  }
}

/** Plain text export: number-tab row + name row + tab row. */
export function tabText(result) {
  const numbers = result.number_tokens || []
  const names = result.note_names || []
  const tabs = result.tabs || []
  const width = Math.max(...names.map((n) => n.length), 4)
  const pad = (s) => (s || 'X').padEnd(width)
  const numLine = numbers.map(pad).join(' ')
  const nameLine = names.map(pad).join(' ')
  const tabLine = tabs.map((t) => (t || 'X').padEnd(width)).join(' ')
  return [
    `${result.key_label || ''}  ${result.harp_note || ''}`,
    `数字谱：${numLine}`,
    `音名谱：${nameLine}`,
    `tab 谱：${tabLine}`,
  ].join('\n')
}

/** Shared cell layout for SVG rendering and PNG export (bar lines from measures). */
export function computeLayout(cells) {
  const SCALE = 26
  const PAD = 12
  let x = PAD
  const items = []
  const barlines = []
  let prevMeasure = null
  for (const c of cells) {
    const w = Math.max(SCALE, c.duration * SCALE)
    if (prevMeasure !== null && c.measure !== prevMeasure) {
      barlines.push({ x })
    }
    prevMeasure = c.measure
    items.push({ ...c, x, w })
    x += w
  }
  return { items, width: Math.max(x + PAD, 600), barlines }
}

/** Cell highlight colors shared by the SVG view and the PNG export. */
export function cellColors(highlight) {
  const map = {
    bend: { fill: '#fffbeb', stroke: '#fcd34d' },
    sub: { fill: '#fef2f2', stroke: '#fca5a5' },
    shift: { fill: '#f1f5f9', stroke: '#cbd5e1' },
    playing: { fill: '#ecfdf5', stroke: '#10b981' },
    default: { fill: '#ffffff', stroke: '#e5e7eb' },
  }
  return map[highlight] || map.default
}

/** Full SVG document string for a sheet (PNG export source). */
export function svgString(sheet) {
  const { items, width, barlines } = computeLayout(sheet.cells)
  const ROW1_Y = 20
  const ROW2_Y = 42
  const ROW3_Y = 64
  const parts = []
  for (const c of items) {
    const colors = cellColors(c.highlight)
    parts.push(`<rect x="${c.x}" y="4" width="${c.w - 2}" height="92" rx="4" fill="${colors.fill}" stroke="${colors.stroke}" stroke-width="1"/>`)
    parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="${ROW1_Y}" text-anchor="middle" font-size="14" font-weight="700" fill="#059669">${c.number}</text>`)
    parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="${ROW2_Y}" text-anchor="middle" font-size="13" font-weight="600" fill="#111827">${c.name}</text>`)
    parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="${ROW3_Y}" text-anchor="middle" font-size="12.5" font-family="monospace" fill="${c.highlight === 'sub' ? '#b91c1c' : '#374151'}">${c.tab}</text>`)
    const arrow = c.breath === 'blow' ? '↑' : c.breath === 'draw' ? '↓' : ''
    const arrowColor = c.breath === 'blow' ? '#059669' : c.breath === 'draw' ? '#2563eb' : '#9ca3af'
    if (arrow) parts.push(`<text x="${c.x + 6}" y="12" font-size="13" fill="${arrowColor}">${arrow}</text>`)
    if (c.slide) parts.push(`<text x="${c.x + c.w - 12}" y="12" font-size="11" fill="#9333ea">滑</text>`)
    if (c.bend > 0) parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="86" text-anchor="middle" font-size="11" fill="#b45309">弯${c.bend}</text>`)
  }
  for (const b of barlines) {
    parts.push(`<line x1="${b.x}" y1="10" x2="${b.x}" y2="94" stroke="#d1d5db" stroke-width="1"/>`)
  }
  for (const ch of sheet.chords) {
    parts.push(`<text x="${12 + ch.start * 26 + 4}" y="108" font-size="12" font-weight="600" fill="#059669">${ch.label}</text>`)
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="112">${parts.join('')}</svg>`
}

/** SVG string -> PNG blob (browser only). */
export async function svgToPng(svg) {
  const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  try {
    const img = new Image()
    await new Promise((resolve, reject) => {
      img.onload = resolve
      img.onerror = reject
      img.src = url
    })
    const canvas = document.createElement('canvas')
    canvas.width = img.width
    canvas.height = img.height
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0)
    return await new Promise((resolve, reject) => {
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG 生成失败'))), 'image/png')
    })
  } finally {
    URL.revokeObjectURL(url)
  }
}
