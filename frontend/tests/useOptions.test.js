import { afterEach, describe, expect, it } from 'vitest'
import { options, patchOptions, resetOptions } from '../src/composables/useOptions.js'
import { TARGET_DEFAULTS } from '../src/constants.js'

afterEach(resetOptions)

describe('useOptions', () => {
  it('patches and persists target options', () => {
    patchOptions({ backend: 'diatonic', harp_key: 'G', position: 2 })
    expect(options.backend).toBe('diatonic')
    expect(options.harp_key).toBe('G')
    expect(JSON.parse(localStorage.getItem('harp.options.v1')).backend).toBe('diatonic')
  })

  it('resets to the contract defaults', () => {
    patchOptions({ transpose_semitones: 7 })
    resetOptions()
    expect(options.transpose_semitones).toBe(TARGET_DEFAULTS.transpose_semitones)
    expect(options.backend).toBe('chromatic')
  })
})
