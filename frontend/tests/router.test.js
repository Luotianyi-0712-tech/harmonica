import { describe, expect, it } from 'vitest'
import { resolveRoute, routeHash } from '../src/router.js'

describe('hash router', () => {
  it('resolves the three pages', () => {
    expect(resolveRoute('#/midi').route).toBe('midi')
    expect(resolveRoute('#/image').route).toBe('image')
    expect(resolveRoute('#/audio').route).toBe('audio')
  })

  it('redirects legacy pages', () => {
    expect(resolveRoute('#/convert').route).toBe('midi')
    expect(resolveRoute('#/omr').route).toBe('image')
    expect(resolveRoute('#/convert').redirect).toBe('#/midi')
  })

  it('opens the drawer for the old interchange page', () => {
    const resolved = resolveRoute('#/harp-tabs')
    expect(resolved.route).toBe('midi')
    expect(resolved.drawer).toBe(true)
    expect(resolved.redirect).toContain('drawer=interchange')
  })

  it('keeps the drawer flag on a route', () => {
    const hash = routeHash('image', { drawer: true })
    expect(hash).toBe('#/image?drawer=interchange')
    expect(resolveRoute(hash)).toMatchObject({ route: 'image', drawer: true })
  })

  it('falls back to midi for unknown hashes', () => {
    expect(resolveRoute('#/nonsense').route).toBe('midi')
  })
})
