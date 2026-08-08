import { describe, expect, it } from 'vitest'
import { errorMessage } from '../api.js'
import { buildSheet, computeLayout, parseTabMeta, tabText } from '../sheet/layout.js'

const result = {
  key_label: 'C（无升降号）',
  harp_note: '基准琴：12 孔 C 调半音阶',
  note_names: ['C4', 'D4', 'E4'],
  tabs: ['1B', '1D', '2B'],
  number_tokens: ['(1)', '(2)', '(3)'],
  melody: [{ midi: 60, start: 0, duration: 1, measure: 1 },
           { midi: 62, start: 1, duration: 1, measure: 1 },
           { midi: 64, start: 2, duration: 1, measure: 1 }],
  bends: [],
  substitutions: [],
  decompositions: [],
  warnings: [],
  suggestions: [],
  chord_labels: [],
  backend: 'chromatic',
}

describe('errorMessage', () => {
  it('reads message field', () => {
    expect(errorMessage({ message: '解析失败' })).toBe('解析失败')
  })
  it('reads nested detail message', () => {
    expect(errorMessage({ detail: { message: '缺输入' } })).toBe('缺输入')
  })
  it('falls back', () => {
    expect(errorMessage(undefined)).toBe('请求失败')
  })
})

describe('parseTabMeta', () => {
  it('parses breath/bend/slide', () => {
    expect(parseTabMeta('3d-2')).toEqual({ breath: 'draw', bend: 2, slide: false })
    expect(parseTabMeta('10Bs')).toEqual({ breath: 'blow', bend: 0, slide: true })
    expect(parseTabMeta('4B')).toEqual({ breath: 'blow', bend: 0, slide: false })
    expect(parseTabMeta('OB4')).toEqual({ breath: 'ob', bend: 0, slide: false })
    expect(parseTabMeta(null)).toEqual({ breath: null, bend: 0, slide: false })
  })
})

describe('buildSheet', () => {
  it('builds cells from result', () => {
    const s = buildSheet(result)
    expect(s.cells).toHaveLength(3)
    expect(s.cells[0]).toMatchObject({ name: 'C4', tab: '1B', number: '(1)', breath: 'blow' })
    expect(s.cells[1].breath).toBe('draw')
  })

  it('marks bend highlights', () => {
    const r = {
      ...result,
      tabs: ['1b', '3d-2'],
      note_names: ['C4', 'A4'],
      melody: [{ midi: 60, start: 0, duration: 1, measure: 1 },
               { midi: 69, start: 1, duration: 1, measure: 1 }],
      bends: [{ tab: '3d-2' }],
    }
    const s = buildSheet(r)
    expect(s.cells[1].highlight).toBe('bend')
  })

  it('marks substitution highlights by original midi', () => {
    const r = {
      ...result,
      tabs: ['4B', '5D'],
      note_names: ['C5', 'D5'],
      melody: [{ midi: 72, start: 0, duration: 1, measure: 1 },
               { midi: 74, start: 1, duration: 1, measure: 1 }],
      substitutions: [{ original_midi: 73, replaced_midi: 74 }],
    }
    const s = buildSheet(r)
    expect(s.cells[1].highlight).toBe('sub')
  })
})

describe('computeLayout', () => {
  it('places bar lines at measure boundaries', () => {
    const cells = [
      { index: 0, duration: 1, measure: 1 },
      { index: 1, duration: 1, measure: 1 },
      { index: 2, duration: 1, measure: 2 },
    ]
    const layout = computeLayout(cells)
    expect(layout.items).toHaveLength(3)
    expect(layout.barlines).toHaveLength(1)
    expect(layout.items[2].x).toBe(layout.barlines[0].x)
  })
})

describe('tabText', () => {
  it('renders three aligned rows', () => {
    const t = tabText(result)
    expect(t).toContain('数字谱：(1)')
    expect(t).toContain('音名谱：C4')
    expect(t).toContain('tab 谱：1B')
    expect(t).toContain('C（无升降号）')
  })
})
