<script setup>
import { computed } from 'vue'
import { displayTab, noteName } from '../review/store.js'

const props = defineProps({
  events: { type: Array, default: () => [] },
  currentIndex: { type: Number, default: -1 },
  selectedIndex: { type: Number, default: -1 },
})
const emit = defineEmits(['select'])

const columns = computed(() => props.events.map((ev, i) => {
  const rest = ev.kind === 'rest'
  const flags = ev.flags || []
  return {
    key: ev.event_id || `ev-${i}`,
    index: ev.index ?? i,
    event: ev,
    rest,
    note: rest ? '休止' : noteName(ev.midi),
    digits: rest ? '0' : `${ev.acc || ''}${ev.degree || ''}${octLabel(ev.oct)}`,
    target: rest ? '0' : displayTab(ev.tab),
    baseline: rest ? '0' : displayTab(ev.baseline_tab),
    flags,
    alert: !rest && (!ev.tab || flags.includes('unresolved')),
    measure: ev.measure,
    isBar: i > 0 && ev.measure !== props.events[i - 1].measure,
  }
}))

function octLabel(oct) {
  if (!oct) return ''
  return oct > 0 ? '↑'.repeat(oct) : '↓'.repeat(-oct)
}

function select(col) {
  emit('select', col.index)
}
</script>

<template>
  <div class="tab-row" data-testid="tab-row">
    <div class="tab-legend">
      <span class="legend-title">指法对照</span>
      <span class="legend-item"><b>基准</b> C 半音阶</span>
      <span class="legend-item"><b>目标</b> {{ events.length ? '当前琴型' : '—' }}</span>
      <span class="legend-item hint">↑ 吹 · ↓ 吸 · 滑=滑键 · 弯N=下弯</span>
    </div>
    <div class="tab-scroll">
      <button
        v-for="col in columns"
        :key="col.key"
        type="button"
        class="tab-col"
        :class="{
          bar: col.isBar,
          rest: col.rest,
          playing: col.index === currentIndex,
          selected: col.index === selectedIndex,
          alert: col.alert,
        }"
        :title="`${col.note} · ${col.target}`"
        @click="select(col)"
      >
        <span class="tab-digit">{{ col.digits }}</span>
        <span class="tab-bar-line" v-if="col.isBar" aria-hidden="true"></span>
        <span class="tab-baseline">{{ col.baseline }}</span>
        <span class="tab-target">{{ col.target }}</span>
        <span class="tab-note">{{ col.note }}</span>
        <span v-if="col.flags.includes('substitution') || col.flags.includes('sub')" class="tab-flag sub">改</span>
        <span v-if="col.flags.includes('bend')" class="tab-flag bend">弯</span>
        <span v-if="col.alert" class="tab-flag unresolved">?</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.tab-row { border: 1px solid var(--border); border-radius: 12px; background: var(--surface); overflow: hidden; }
.tab-legend { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 8px 12px; border-bottom: 1px solid var(--border); background: #fcfefd; font-size: 11px; color: var(--text-faint); }
.legend-title { font-weight: 700; color: var(--text-soft); }
.legend-item b { color: var(--text-soft); font-weight: 600; }
.legend-item.hint { margin-left: auto; }
.tab-scroll { display: flex; align-items: stretch; overflow-x: auto; padding: 6px 8px 8px; gap: 2px; scrollbar-width: thin; }
.tab-col { position: relative; display: grid; gap: 1px; justify-items: center; min-width: 52px; padding: 6px 4px 5px; border: 1px solid transparent; border-radius: 7px; background: none; cursor: pointer; font-family: inherit; color: inherit; }
.tab-col:hover { background: var(--accent-pale); }
.tab-col.playing { background: #ecfdf5; border-color: #10b981; }
.tab-col.selected { background: #eff6ff; border-color: #2563eb; }
.tab-col.alert { background: #fff7ed; }
.tab-col.rest { opacity: .72; }
.tab-digit { font-size: 11px; color: var(--accent-strong); font-weight: 700; line-height: 1.2; }
.tab-baseline { font-family: ui-monospace, Consolas, monospace; font-size: 11px; color: var(--text-faint); line-height: 1.25; }
.tab-target { font-family: ui-monospace, Consolas, monospace; font-size: 13px; font-weight: 700; color: var(--text); line-height: 1.3; }
.tab-note { font-size: 10px; color: var(--text-faint); }
.tab-bar-line { position: absolute; left: -3px; top: 6px; bottom: 6px; width: 1px; background: var(--border); }
.tab-flag { position: absolute; top: 1px; right: 2px; font-size: 9px; border-radius: 4px; padding: 0 3px; line-height: 1.4; }
.tab-flag.sub { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }
.tab-flag.bend { background: #fffbeb; color: #b45309; border: 1px solid #fde68a; }
.tab-flag.unresolved { background: #fef2f2; color: #b91c1c; border: 1px solid #fca5a5; }
@media (max-width: 700px) {
  .tab-col { min-width: 48px; }
  .legend-item.hint { display: none; }
}
</style>
