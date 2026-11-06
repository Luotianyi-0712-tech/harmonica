/** Hash router for the three-page app, plus legacy redirects.
 *
 * Routes are intentionally tiny strings ("midi" / "image" / "audio"); the
 * interchange drawer is a query flag instead of a fourth page, so opening it
 * never remounts the page and never loses the current result.
 */
import { onBeforeUnmount, ref } from 'vue'

export const NAV_ITEMS = [
  { key: 'midi', label: 'MIDI → 口琴谱', short: 'MIDI', hash: '#/midi' },
  { key: 'image', label: '图片 → 口琴谱', short: '图片', hash: '#/image' },
  { key: 'audio', label: '音频 → 口琴谱', short: '音频', hash: '#/audio' },
]

export const ROUTE_KEYS = NAV_ITEMS.map((item) => item.key)

const LEGACY = {
  '': 'midi',
  convert: 'midi',
  omr: 'image',
  'harp-tabs': 'midi',
}

/** Pure hash resolver (exported for tests and for the legacy redirect). */
export function resolveRoute(rawHash = '') {
  const raw = String(rawHash || '').replace(/^#/, '')
  const [pathPart, queryPart = ''] = raw.split('?')
  const path = pathPart.replace(/^\/+/, '').replace(/\/+$/, '').toLowerCase()
  const params = new URLSearchParams(queryPart)
  const drawer = params.get('drawer') === 'interchange'
  if (ROUTE_KEYS.includes(path)) {
    return { route: path, drawer, redirect: null }
  }
  if (path === 'harp-tabs') {
    return { route: 'midi', drawer: true, redirect: routeHash('midi', { drawer: true }) }
  }
  const fallback = LEGACY[path] || 'midi'
  return { route: fallback, drawer, redirect: routeHash(fallback) }
}

export function routeHash(route, { drawer = false } = {}) {
  const key = ROUTE_KEYS.includes(route) ? route : 'midi'
  return `#/${key}${drawer ? '?drawer=interchange' : ''}`
}

function readLocation() {
  if (typeof window === 'undefined') return { route: 'midi', drawer: false, redirect: null }
  return resolveRoute(window.location.hash)
}

/** Reactive hash route. Returns { route, drawer, navigate, openDrawer, closeDrawer }. */
export function useHashRoute() {
  const current = ref(readLocation())
  const route = ref(current.value.route)
  const drawer = ref(current.value.drawer)

  function apply() {
    const next = readLocation()
    if (next.redirect) {
      try {
        window.history.replaceState(null, '', next.redirect)
      } catch (_) {
        window.location.hash = next.redirect
      }
    }
    route.value = next.route
    drawer.value = next.drawer
  }

  function navigate(key) {
    const hash = routeHash(key, { drawer: drawer.value })
    if (window.location.hash === hash) apply()
    else window.location.hash = hash
  }

  function openDrawer() {
    window.location.hash = routeHash(route.value, { drawer: true })
  }

  function closeDrawer() {
    window.location.hash = routeHash(route.value)
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('hashchange', apply)
    onBeforeUnmount(() => window.removeEventListener('hashchange', apply))
    if (!window.location.hash || window.location.hash === '#') {
      navigate('midi')
    } else if (current.value.redirect) {
      apply()
    }
  }

  return { route, drawer, navigate, openDrawer, closeDrawer }
}
