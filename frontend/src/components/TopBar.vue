<script setup>
import { NAV_ITEMS, ROUTE_KEYS } from '../router.js'
import { APP_VERSION } from '../constants.js'

defineProps({
  route: { type: String, default: 'midi' },
  drawerOpen: { type: Boolean, default: false },
  mock: { type: Boolean, default: false },
})
const emit = defineEmits(['navigate', 'open-interchange'])

function go(key) {
  if (ROUTE_KEYS.includes(key)) emit('navigate', key)
}
</script>

<template>
  <header class="topbar" role="banner">
    <button class="brand" type="button" title="回到 MIDI 页" @click="go('midi')">
      <span class="mark" aria-hidden="true"></span>
      <span class="brand-text">口琴谱工坊</span>
      <span class="brand-sub">Harmonica Sheet Studio</span>
    </button>

    <nav class="nav" aria-label="主导航">
      <button
        v-for="item in NAV_ITEMS"
        :key="item.key"
        class="nav-btn"
        :class="{ active: route === item.key }"
        type="button"
        :aria-current="route === item.key ? 'page' : undefined"
        :data-route="item.key"
        @click="go(item.key)"
      >
        <span class="nav-full">{{ item.label }}</span>
        <span class="nav-short">{{ item.short }}</span>
      </button>
    </nav>

    <div class="top-actions">
      <button
        class="ghost interchange-btn"
        :class="{ active: drawerOpen }"
        type="button"
        data-testid="open-interchange"
        @click="emit('open-interchange')"
      >
        <span class="interchange-icon" aria-hidden="true">⇄</span>
        <span class="interchange-label">口琴谱互转</span>
      </button>
      <span class="app-version" title="构建版本">{{ APP_VERSION }}</span>
      <span v-if="mock" class="mock-chip">演示数据</span>
    </div>
  </header>
</template>

<style scoped>
.topbar { position: sticky; top: 0; z-index: 60; display: flex; align-items: center; gap: 10px; height: 58px; padding: 0 18px; background: rgba(255, 255, 255, .92); backdrop-filter: blur(12px); border-bottom: 1px solid var(--border); }
.brand { display: flex; align-items: center; gap: 9px; background: none; border: none; cursor: pointer; padding: 4px 6px; border-radius: 8px; color: var(--text); font-family: inherit; }
.brand:hover { background: var(--accent-pale); }
.mark { width: 16px; height: 16px; border-radius: 5px; background: linear-gradient(135deg, #10b981, #0d9488); box-shadow: 0 2px 6px rgba(16, 185, 129, .35); }
.brand-text { font-weight: 800; font-size: 15px; letter-spacing: .02em; }
.brand-sub { font-size: 10px; letter-spacing: .14em; color: var(--text-faint); text-transform: uppercase; }
.nav { display: flex; align-items: center; gap: 2px; margin-left: 12px; }
.nav-btn { border: none; background: none; font-family: inherit; font-size: 13.5px; color: var(--text-soft); padding: 8px 12px; border-radius: 8px; cursor: pointer; }
.nav-btn:hover { background: var(--accent-pale); color: var(--accent-strong); }
.nav-btn.active { background: var(--accent-pale); color: var(--accent-strong); font-weight: 700; }
.nav-short { display: none; }
.top-actions { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.interchange-btn { display: inline-flex; align-items: center; gap: 6px; }
.interchange-btn.active { border-color: var(--accent); color: var(--accent-strong); background: var(--accent-pale); }
.interchange-icon { font-size: 15px; line-height: 1; }
.app-version { font-size: 10.5px; letter-spacing: .06em; color: var(--text-faint); font-family: ui-monospace, Consolas, monospace; }
.mock-chip { font-size: 10.5px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
@media (max-width: 860px) {
  .brand-sub, .app-version { display: none; }
  .nav-btn { padding: 8px 8px; font-size: 13px; }
}
@media (max-width: 700px) {
  .topbar { position: fixed; left: 0; right: 0; bottom: 0; top: auto; height: calc(58px + env(safe-area-inset-bottom)); padding-bottom: env(safe-area-inset-bottom); border-top: 1px solid var(--border); border-bottom: none; background: rgba(255, 255, 255, .97); }
  .brand { display: none; }
  .nav { flex: 1; margin-left: 0; justify-content: space-around; }
  .nav-btn { min-width: 72px; min-height: 44px; font-size: 12px; display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .nav-full { display: none; }
  .nav-short { display: inline; font-weight: 700; }
  .top-actions { margin-left: 0; }
  .interchange-btn { width: 44px; height: 44px; padding: 0; justify-content: center; }
  .interchange-label { display: none; }
  .interchange-icon { font-size: 19px; }
  .mock-chip { display: none; }
}
</style>
