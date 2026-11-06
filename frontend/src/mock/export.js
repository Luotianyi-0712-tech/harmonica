/** Local export generation for mock mode: valid-enough MIDI/PDF/SVG/PNG. */

function vlq(value) {
  const bytes = []
  let v = value
  while (true) {
    bytes.unshift(v & 0x7f)
    v >>= 7
    if (!v) break
  }
  for (let i = 0; i < bytes.length - 1; i += 1) bytes[i] |= 0x80
  return bytes
}

function u32(n) {
  return [(n >>> 24) & 0xff, (n >>> 16) & 0xff, (n >>> 8) & 0xff, n & 0xff]
}

function str(s) {
  return Array.from(s).map((c) => c.charCodeAt(0))
}

export function buildMidi({ melody = [], tempo = 96, fifths = 0, meter = '4/4' }) {
  const ppq = 480
  const header = [...str('MThd'), ...u32(6), 0, 1, 0, 2, (ppq >> 8) & 0xff, ppq & 0xff]
  const tempoUs = Math.round(60000000 / tempo)
  const [num, den] = String(meter).split('/').map((x) => parseInt(x, 10) || 4)
  const dd = { 1: 0, 2: 1, 4: 2, 8: 3, 16: 4 }[den] ?? 2

  const meta = []
  meta.push(0, 0xff, 0x51, 3, (tempoUs >> 16) & 0xff, (tempoUs >> 8) & 0xff, tempoUs & 0xff)
  meta.push(0, 0xff, 0x59, 2, fifths & 0xff, 0)
  meta.push(0, 0xff, 0x58, 4, num, dd, 0x18, 0x08)
  meta.push(0, 0xff, 0x2f, 0)

  const evs = []
  for (const n of melody) {
    const t0 = Math.round((n.start || 0) * ppq)
    const t1 = Math.max(t0 + 1, Math.round(((n.start || 0) + (n.duration || 1)) * ppq))
    evs.push([t0, 0x90, n.midi, 0x60])
    evs.push([t1, 0x80, n.midi, 0])
  }
  evs.sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const track = []
  let prev = 0
  for (const [t, kind, midi, vel] of evs) {
    track.push(...vlq(t - prev), kind, midi, vel)
    prev = t
  }
  track.push(0, 0xff, 0x2f, 0)

  const track0 = [...str('MTrk'), ...u32(meta.length), ...meta]
  const track1 = [...str('MTrk'), ...u32(track.length), ...track]
  return new Uint8Array([...header, ...track0, ...track1])
}

function pdfEscape(s) {
  return String(s).replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)')
}

function ascii(s) {
  return String(s).replace(/[^\x20-\x7e]/g, '?')
}

/** Minimal one-page PDF with Helvetica text lines (mock only). */
export function buildPdf(lines = []) {
  const content = ['BT', '/F1 14 Tf', '56 792 Td', '18 TL']
  lines.slice(0, 42).forEach((line, i) => {
    if (i) content.push('T*')
    content.push(`(${pdfEscape(ascii(line))}) Tj`)
  })
  content.push('ET')
  const stream = content.join('\n')
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
  ]
  let out = '%PDF-1.4\n'
  const offsets = [0]
  objects.forEach((body, i) => {
    offsets.push(out.length)
    out += `${i + 1} 0 obj\n${body}\nendobj\n`
  })
  const xref = out.length
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  for (let i = 1; i <= objects.length; i += 1) {
    out += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`
  }
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  return new Uint8Array(Array.from(out).map((c) => c.charCodeAt(0)))
}

/** Rasterize an SVG string to PNG in a browser; returns a rejected promise in SSR/tests. */
export function svgToPngBlob(svg) {
  if (typeof document === 'undefined') return Promise.reject(new Error('canvas unavailable'))
  const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      try {
        // Layout JSON is already in 300dpi page pixels (A4 2480×3508).
        const canvas = document.createElement('canvas')
        canvas.width = img.width || 2480
        canvas.height = img.height || 3508
        const ctx = canvas.getContext('2d')
        ctx.fillStyle = '#fff'
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
        canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG 生成失败'))), 'image/png')
      } catch (err) {
        reject(err)
      } finally {
        URL.revokeObjectURL(url)
      }
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('SVG 渲染失败'))
    }
    img.src = url
  })
}

export function exportFilename(result, format) {
  const title = (result?.score?.title || 'harp-tab')
    .replace(/[\\/:*?"<>|\s]+/g, '-').slice(0, 60)
  const backend = result?.target?.backend || 'chromatic'
  const key = (result?.score?.fifths >= 0 ? 'sharp' : 'flat')
  const ext = { png: 'png', pdf: 'pdf', svg: 'svg', midi: 'mid', text: 'txt' }[format] || 'bin'
  return `${title || 'harp-tab'}-${backend}-${key}.${ext}`
}
