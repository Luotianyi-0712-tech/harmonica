import { describe, expect, it } from 'vitest'
import {
  allConfirmed, buildReviewItems, noteName, pendingCount, reviewReducer,
  unresolvedMarkers,
} from './store.js'

const result = {
  note_names: ['C5', 'D5'],
  bends: [{ note_midi: 73, tab: '4d-1', technique: 'L1', measure: 2 }],
  substitutions: [{ original_midi: 75, replaced_midi: 76, reason: 'strong', measure: 1 }],
}

describe('buildReviewItems', () => {
  it('builds bend and sub items', () => {
    const items = buildReviewItems(result)
    expect(items).toHaveLength(2)
    expect(items[0].kind).toBe('bend')
    expect(items[1].kind).toBe('sub')
    expect(items[1].candidates).toEqual([76, 75])
  })
})

describe('reviewReducer', () => {
  it('accept/reject/replace', () => {
    let items = buildReviewItems(result)
    items = reviewReducer(items, { type: 'accept', id: 'bend-0' })
    expect(items[0].status).toBe('accepted')
    items = reviewReducer(items, { type: 'reject', id: 'sub-0' })
    expect(items[1].status).toBe('rejected')
    expect(items[1].replacement).toBe(75)
    items = reviewReducer(items, { type: 'replace', id: 'sub-0', midi: 77 })
    expect(items[1].status).toBe('accepted')
    expect(items[1].replacement).toBe(77)
  })

  it('allConfirmed gates export', () => {
    const items = buildReviewItems(result)
    expect(allConfirmed(items)).toBe(false)
    expect(pendingCount(items)).toBe(2)
    const done = reviewReducer(reviewReducer(items, { type: 'accept', id: 'bend-0' }),
                               { type: 'accept', id: 'sub-0' })
    expect(allConfirmed(done)).toBe(true)
    expect(pendingCount(done)).toBe(0)
  })
})

describe('unresolvedMarkers', () => {
  it('marks rejected substitutions', () => {
    const items = reviewReducer(buildReviewItems(result), { type: 'reject', id: 'sub-0' })
    const markers = unresolvedMarkers(items, result)
    expect(markers).toHaveLength(1)
    expect(markers[0]).toContain('第 1 小节')
  })
})

describe('noteName', () => {
  it('formats pitch names', () => {
    expect(noteName(60)).toBe('C4')
    expect(noteName(73)).toBe('C#5')
    expect(noteName(95)).toBe('B6')
  })
})
