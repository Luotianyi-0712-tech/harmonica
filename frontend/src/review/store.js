/** Review workflow state machine for Result v2 (contracts §4, §9, I7).
 *
 * The backend returns `reviews[]` (bend / substitution / octave shift /
 * low-confidence). The UI must confirm them before export; unresolved target
 * tabs (`tab: null`) also block export.
 */

export function buildReviewItems(result) {
  if (!result) return []
  if (Array.isArray(result.reviews) && result.reviews.length) {
    return result.reviews.map((r, i) => normalizeReview(r, i))
  }
  const items = []
  ;(result.bends || []).forEach((b, i) => {
    items.push(normalizeReview({
      id: `bend-${i}`, kind: 'bend', note_midi: b.note_midi, tab: b.tab,
      technique: b.technique, measure: b.measure, reason: '需要弯音技巧',
    }, i))
  })
  ;(result.substitutions || []).forEach((s, i) => {
    items.push(normalizeReview({
      id: `sub-${i}`, kind: 'sub', original_midi: s.original_midi,
      replaced_midi: s.replaced_midi, measure: s.measure, reason: s.reason,
    }, i))
  })
  ;(result.decompositions || []).forEach((d, i) => {
    items.push(normalizeReview({
      id: `decomp-${i}`, kind: d.action || 'octave_shift', measure: d.measure,
      detail: d.detail, reason: '', status: 'accepted',
    }, i))
  })
  return items
}

function normalizeReview(raw, index) {
  const kind = raw.kind || 'review'
  return {
    id: raw.id || `review-${index}`,
    kind,
    measure: raw.measure ?? 0,
    note_midi: raw.note_midi ?? raw.replaced_midi ?? null,
    original_midi: raw.original_midi ?? null,
    replaced_midi: raw.replaced_midi ?? null,
    replacement: raw.replacement ?? null,
    candidates: raw.candidates || (raw.replaced_midi != null ? [raw.replaced_midi, raw.original_midi] : []),
    tab: raw.tab || '',
    technique: raw.technique || '',
    detail: raw.detail || '',
    reason: raw.reason || '',
    status: raw.status || 'pending',
  }
}

export function reviewReducer(items, action) {
  switch (action.type) {
    case 'accept':
      return items.map((it) => (it.id === action.id
        ? { ...it, status: 'accepted', replacement: it.kind === 'sub' ? (it.replacement ?? it.replaced_midi) : null }
        : it))
    case 'reject':
      return items.map((it) => (it.id === action.id
        ? { ...it, status: 'rejected', replacement: it.original_midi }
        : it))
    case 'replace':
      return items.map((it) => (it.id === action.id
        ? { ...it, status: 'accepted', replacement: action.midi }
        : it))
    case 'accept-all':
      return items.map((it) => (it.status === 'pending'
        ? { ...it, status: 'accepted', replacement: it.kind === 'sub' ? (it.replacement ?? it.replaced_midi) : null }
        : it))
    default:
      return items
  }
}

export function allConfirmed(items) {
  return items.every((it) => it.status !== 'pending')
}

export function pendingCount(items) {
  return items.filter((it) => it.status === 'pending').length
}

export function unresolvedEvents(result) {
  return (result?.events || []).filter(
    (e) => e.kind === 'note' && (e.tab == null || (e.flags || []).includes('unresolved')),
  )
}

/** Export gate shared by ResultWorkbench and ExportMenu (I7). */
export function exportGate(result, items = []) {
  const pending = pendingCount(items)
  if (pending > 0) {
    return { canExport: false, reason: `还有 ${pending} 条复核未确认` }
  }
  const unresolved = unresolvedEvents(result)
  if (unresolved.length > 0) {
    return { canExport: false, reason: `还有 ${unresolved.length} 个音未解决，请先换琴或改音` }
  }
  if (result?.reviews?.length && items.every((i) => i.status === 'rejected')) {
    return { canExport: true, reason: '' }
  }
  return { canExport: true, reason: '' }
}

export function reviewSummary(items) {
  return items.reduce((acc, it) => {
    acc[it.status] = (acc[it.status] || 0) + 1
    return acc
  }, {})
}

export function noteName(midi) {
  if (midi == null || Number.isNaN(Number(midi))) return '—'
  const pcs = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
  const m = Number(midi)
  return `${pcs[((m % 12) + 12) % 12]}${Math.floor(m / 12) - 1}`
}

export function reviewLabel(kind) {
  return {
    bend: '弯音点', sub: '改音点', substitution: '改音点',
    octave_shift: '八度移位', low_confidence: '低置信音', unresolved: '未解决音',
    decomp: '谱面拆解', chord_collapsed: '和弦折叠', ornament_dropped: '装饰音丢弃',
  }[kind] || '复核项'
}

/** Display-only conversion of the backend's canonical tab token to the
 *  readable 吹/吸 form. The canonical text (`layers.tab_text`) remains the
 *  single source of truth for copy/export; this helper never feeds a parser. */
export function displayTab(tab) {
  if (tab == null || tab === '') return '?'
  const text = String(tab)
  if (text.includes('↑') || text.includes('↓') || text.includes('超') || text.includes('滑')) return text
  const ob = /^OB(\d{1,2})$/.exec(text)
  if (ob) return `${ob[1]}超`
  const chrom = /^(\d{1,2})([BD])(s?)$/.exec(text)
  if (chrom) return `${chrom[1]}${chrom[2] === 'B' ? '↑' : '↓'}${chrom[3] ? '滑' : ''}`
  const ten = /^(\d{1,2})([bd])(?:-(\d))?$/.exec(text)
  if (ten) return `${ten[1]}${ten[2] === 'b' ? '↑' : '↓'}${ten[3] ? `弯${ten[3]}` : ''}`
  return text
}
