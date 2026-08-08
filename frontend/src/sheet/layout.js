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
  const cells = []
  let beat = 0
  const melody = result.melody || []
  for (let i = 0; i < tabs.length; i++) {
    const meta = parseTabMeta(tabs[i])
    const midi = melody[i] ? melody[i].midi : null
    let highlight = null
    if (tabs[i] && bendTabs.has(tabs[i])) highlight = 'bend'
    else if (midi != null && (result.substitutions || []).some((s) => s.replaced_midi === midi)) {
      highlight = 'sub'
    } else if ((result.decompositions || []).some(
      (d) => d.action === 'octave_shift' && d.measure === melody[i]?.measure)) {
      highlight = 'shift'
    }
    cells.push({
      index: i,
      name: names[i] || '',
      tab: tabs[i] || '?',
      midi,
      breath: meta.breath,
      bend: meta.bend,
      slide: meta.slide,
      highlight,
      start: melody[i] ? melody[i].start : beat,
      duration: melody[i] ? melody[i].duration : 1,
      measure: melody[i] ? melody[i].measure : 0,
    })
    beat += melody[i] ? melody[i].duration : 1
  }
  const barlines = []
  for (let m = 1; m <= 40; m++) barlines.push(m * 4)
  return {
    cells,
    barlines: barlines.filter((b) => b < (melody.length ? melody[melody.length - 1].start + 4 : 4)),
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

/** Plain text export: name row + tab row (forum/group friendly). */
export function tabText(result) {
  const names = result.note_names || []
  const tabs = result.tabs || []
  const nameLine = names.map((n) => n.padEnd(5)).join(' ')
  const tabLine = tabs.map((t) => (t || 'X').padEnd(5)).join(' ')
  const head = [
    `${result.key_label || ''}  ${result.harp_note || ''}`,
    `旋律（音名 → tab）：`,
  ]
  return [...head, nameLine, tabLine].join('\n')
}

/** Shared cell layout for SVG rendering and PNG export. */
export function computeLayout(cells) {
  const SCALE = 26
  const PAD = 12
  let x = PAD
  const items = []
  for (const c of cells) {
    const w = Math.max(SCALE, c.duration * SCALE)
    items.push({ ...c, x, w })
    x += w
  }
  return { items, width: Math.max(x + PAD, 600) }
}

/** Full SVG document string for a sheet (PNG export source). */
export function svgString(sheet) {
  const { items, width } = computeLayout(sheet.cells)
  const ROW1_Y = 22
  const ROW2_Y = 44
  const parts = []
  for (const c of items) {
    const fill = c.highlight === 'bend' ? '#fffbeb'
      : c.highlight === 'sub' ? '#fef2f2'
        : c.highlight === 'shift' ? '#f1f5f9' : '#ffffff'
    const stroke = c.highlight === 'bend' ? '#fcd34d'
      : c.highlight === 'sub' ? '#fca5a5'
        : c.highlight === 'shift' ? '#cbd5e1' : '#e5e7eb'
    parts.push(`<rect x="${c.x}" y="4" width="${c.w - 2}" height="76" rx="4" fill="${fill}" stroke="${stroke}" stroke-width="1"/>`)
    parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="${ROW1_Y}" text-anchor="middle" font-size="13" font-weight="600" fill="#111827">${c.name}</text>`)
    parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="${ROW2_Y}" text-anchor="middle" font-size="12.5" font-family="monospace" fill="${c.highlight === 'sub' ? '#b91c1c' : '#374151'}">${c.tab}</text>`)
    const arrow = c.breath === 'blow' ? '↑' : c.breath === 'draw' ? '↓' : ''
    const arrowColor = c.breath === 'blow' ? '#059669' : c.breath === 'draw' ? '#2563eb' : '#9ca3af'
    if (arrow) parts.push(`<text x="${c.x + 6}" y="12" font-size="13" fill="${arrowColor}">${arrow}</text>`)
    if (c.slide) parts.push(`<text x="${c.x + c.w - 12}" y="12" font-size="11" fill="#9333ea">滑</text>`)
    if (c.bend > 0) parts.push(`<text x="${c.x + (c.w - 2) / 2}" y="68" text-anchor="middle" font-size="11" fill="#b45309">弯${c.bend}</text>`)
  }
  for (const b of sheet.barlines) {
    parts.push(`<line x1="${12 + b * 26}" y1="10" x2="${12 + b * 26}" y2="78" stroke="#d1d5db" stroke-width="1"/>`)
  }
  for (const ch of sheet.chords) {
    parts.push(`<text x="${12 + ch.start * 26 + 4}" y="92" font-size="12" font-weight="600" fill="#059669">${ch.label}</text>`)
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="96">${parts.join('')}</svg>`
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
