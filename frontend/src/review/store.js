/** Review workflow state machine (pure). */
export function buildReviewItems(result) {
  const items = []
  ;(result.bends || []).forEach((b, i) => {
    items.push({
      id: `bend-${i}`,
      kind: 'bend',
      note_midi: b.note_midi,
      tab: b.tab,
      technique: b.technique,
      measure: b.measure,
      status: 'pending',
      reason: `需要弯音技巧（${b.technique}）`,
    })
  })
  ;(result.substitutions || []).forEach((s, i) => {
    items.push({
      id: `sub-${i}`,
      kind: 'sub',
      original_midi: s.original_midi,
      replaced_midi: s.replaced_midi,
      measure: s.measure,
      status: 'pending',
      reason: s.reason,
      replacement: null,
      candidates: [s.replaced_midi, s.original_midi],
    })
  })
  ;(result.decompositions || []).forEach((d, i) => {
    items.push({
      id: `decomp-${i}`,
      kind: 'decomp',
      action: d.action,
      measure: d.measure,
      detail: d.detail,
      status: 'accepted',
      reason: '',
    })
  })
  return items
}

export function reviewReducer(items, action) {
  switch (action.type) {
    case 'accept': {
      return items.map((it) =>
        it.id === action.id ? { ...it, status: 'accepted', replacement: it.kind === 'sub' ? (it.replacement || it.replaced_midi) : null } : it)
    }
    case 'reject': {
      return items.map((it) =>
        it.id === action.id ? { ...it, status: 'rejected', replacement: it.original_midi } : it)
    }
    case 'replace': {
      return items.map((it) =>
        it.id === action.id ? { ...it, status: 'accepted', replacement: action.midi } : it)
    }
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

/** Notes a rejected/replaced item contributes to the export text. */
export function unresolvedMarkers(items, result) {
  const markers = []
  const names = result.note_names || []
  items.forEach((it) => {
    if (it.kind !== 'sub') return
    if (it.status === 'rejected') {
      markers.push(`改音点已拒绝：第 ${it.measure} 小节 ${noteName(it.original_midi)} 恢复原音（该音在目标琴可能无法演奏）`)
    } else if (it.status === 'accepted' && it.replacement != null && it.replacement !== it.replaced_midi) {
      markers.push(`改音点已替换：第 ${it.measure} 小节 → ${noteName(it.replacement)}（未重新查表）`)
    }
  })
  return markers
}

export function noteName(midi) {
  const pcs = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
  return `${pcs[((midi % 12) + 12) % 12]}${Math.floor(midi / 12) - 1}`
}
