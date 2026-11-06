import { ref } from 'vue'

export const NAV_ITEMS = [
  { key: 'harp-tabs', label: '口琴谱互转' },
  { key: 'convert', label: '钢琴·吉他谱 → 口琴谱' },
  { key: 'omr', label: '图片 → 简谱' },
  { key: 'audio', label: '音频 → 口琴谱' },
]

export function useHashRoute() {
  const route = ref(hashToKey())
  window.addEventListener('hashchange', () => {
    route.value = hashToKey()
  })
  return route
}

function hashToKey() {
  const h = window.location.hash.replace('#/', '').replace('#', '')
  return NAV_ITEMS.some((n) => n.key === h) ? h : 'convert'
}

export function navigate(key) {
  window.location.hash = `#/${key}`
}
