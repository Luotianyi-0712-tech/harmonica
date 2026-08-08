import { describe, expect, it } from 'vitest'
import { buildConvertForm } from './api.js'

describe('buildConvertForm', () => {
  it('encodes options into form fields', () => {
    const fd = buildConvertForm({
      file: 'FILE',
      fmt: 'musicxml',
      options: {
        backend: 'diatonic',
        bend_level: 'L1',
        overblow: true,
        transpose_semitones: 2,
        apply_key_adaptation: 'G',
        suggest_adaptation: true,
        chosen_voice: 1,
        include_accompaniment: true,
      },
    })
    expect(fd.get('file')).toBe('FILE')
    expect(fd.get('fmt')).toBe('musicxml')
    expect(fd.get('backend')).toBe('diatonic')
    expect(fd.get('bend_level')).toBe('L1')
    expect(fd.get('overblow')).toBe('true')
    expect(fd.get('transpose_semitones')).toBe('2')
    expect(fd.get('apply_key_adaptation')).toBe('G')
    expect(fd.get('suggest_adaptation')).toBe('true')
    expect(fd.get('chosen_voice')).toBe('1')
    expect(fd.get('include_accompaniment')).toBe('true')
  })

  it('defaults chromatic L2', () => {
    const fd = buildConvertForm({ text: 'x', fmt: 'musicxml', options: {} })
    expect(fd.get('backend')).toBe('chromatic')
    expect(fd.get('bend_level')).toBe('L2')
    expect(fd.get('overblow')).toBe('false')
    expect(fd.get('transpose_semitones')).toBe('0')
    expect(fd.get('suggest_adaptation')).toBe('false')
  })
})
