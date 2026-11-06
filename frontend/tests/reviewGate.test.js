import { describe, expect, it } from 'vitest'
import {
  allConfirmed, buildReviewItems, exportGate, pendingCount, reviewReducer,
} from '../src/review/store.js'
import { makeResult } from './helpers.js'

const reviews = [
  { id: 'r1', kind: 'bend', measure: 1, note_midi: 60, tab: '1↑', status: 'pending', reason: '弯音' },
  { id: 'r2', kind: 'sub', measure: 2, original_midi: 66, replaced_midi: 67, status: 'pending' },
]

describe('review gate', () => {
  it('builds items and counts pending', () => {
    const items = buildReviewItems(makeResult({ reviews }))
    expect(items).toHaveLength(2)
    expect(pendingCount(items)).toBe(2)
    expect(allConfirmed(items)).toBe(false)
  })

  it('accept-all confirms and opens the export gate', () => {
    let items = buildReviewItems(makeResult({ reviews }))
    items = reviewReducer(items, { type: 'accept-all' })
    expect(allConfirmed(items)).toBe(true)
    expect(exportGate(makeResult({ reviews }), items).canExport).toBe(true)
  })

  it('reports pending reviews as the export reason', () => {
    const items = buildReviewItems(makeResult({ reviews }))
    const gate = exportGate(makeResult({ reviews }), items)
    expect(gate.canExport).toBe(false)
    expect(gate.reason).toContain('复核')
  })

  it('blocks unresolved target notes even with no reviews', () => {
    const result = makeResult({
      reviews: [],
      events: [{ index: 0, event_id: 'n0', kind: 'note', midi: 66, tab: null, flags: ['unresolved'], beats: 1, measure: 1 }],
    })
    const gate = exportGate(result, [])
    expect(gate.canExport).toBe(false)
    expect(gate.reason).toContain('未解决')
  })

  it('support reject/replace transitions', () => {
    let items = buildReviewItems(makeResult({ reviews }))
    items = reviewReducer(items, { type: 'reject', id: 'r1' })
    expect(items[0].status).toBe('rejected')
    items = reviewReducer(items, { type: 'replace', id: 'r2', midi: 65 })
    expect(items[1].status).toBe('accepted')
    expect(items[1].replacement).toBe(65)
  })
})
