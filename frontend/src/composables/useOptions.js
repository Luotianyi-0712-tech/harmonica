/** Cross-page target options, persisted in localStorage.
 *
 * The store is module-level on purpose (no Pinia dependency). Pages,
 * ParamBar and the interchange drawer all read the same object, so a target
 * change on one page is remembered on the next.
 */
import { reactive } from 'vue'
import { TARGET_DEFAULTS } from '../constants.js'

const STORAGE_KEY = 'harp.options.v1'

function readStorage() {
  if (typeof localStorage === 'undefined') return {}
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch (_) {
    return {}
  }
}

function writeStorage(value) {
  if (typeof localStorage === 'undefined') return
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(value)) } catch (_) { /* private mode */ }
}

export const options = reactive({ ...TARGET_DEFAULTS, ...readStorage() })

export function patchOptions(patch = {}) {
  Object.assign(options, patch)
  writeStorage(options)
  return options
}

export function resetOptions() {
  Object.assign(options, TARGET_DEFAULTS)
  writeStorage(options)
  return options
}

export function useOptions() {
  return { options, patchOptions, resetOptions }
}
