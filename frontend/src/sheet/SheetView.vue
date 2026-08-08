<script setup>
import { computed } from 'vue'

const props = defineProps({
  sheet: { type: Object, required: true },
  playingIndex: { type: Number, default: -1 },
})
const emit = defineEmits(['note-click'])

const SCALE = 26
const ROW1_Y = 22
const ROW2_Y = 44
const PAD = 12

const view = computed(() => {
  const cells = props.sheet.cells
  let x = PAD
  const items = []
  for (const c of cells) {
    const w = Math.max(SCALE, c.duration * SCALE)
    items.push({ ...c, x, w })
    x += w
  }
  const width = Math.max(x + PAD, 600)
  return { items, width }
})

function breathArrow(c) {
  if (c.breath === 'blow') return '↑'
  if (c.breath === 'draw') return '↓'
  return ''
}

function breathColor(c) {
  return c.breath === 'blow' ? '#059669' : c.breath === 'draw' ? '#2563eb' : '#9ca3af'
}
</script>

<template>
  <div style="overflow-x:auto">
    <svg :width="view.width" height="96" xmlns="http://www.w3.org/2000/svg">
      <g v-for="c in view.items" :key="c.index">
        <rect :x="c.x" :y="4" :width="c.w - 2" height="76" rx="4"
              :fill="c.highlight === 'bend' ? '#fffbeb'
                     : c.highlight === 'sub' ? '#fef2f2'
                     : c.highlight === 'shift' ? '#f1f5f9'
                     : playingIndex === c.index ? '#ecfdf5'
                     : '#ffffff'"
              :stroke="playingIndex === c.index ? '#10b981'
                       : c.highlight === 'bend' ? '#fcd34d'
                       : c.highlight === 'sub' ? '#fca5a5'
                       : c.highlight === 'shift' ? '#cbd5e1'
                       : '#e5e7eb'"
              :stroke-width="playingIndex === c.index ? 2 : 1" @click="emit('note-click', c)"
              style="cursor:pointer" />
        <text :x="c.x + (c.w - 2) / 2" :y="ROW1_Y" text-anchor="middle"
              font-size="13" font-weight="600" fill="#111827"
              @click="emit('note-click', c)" style="cursor:pointer">{{ c.name }}</text>
        <text :x="c.x + (c.w - 2) / 2" :y="ROW2_Y" text-anchor="middle"
              font-size="12.5" font-family="ui-monospace,Consolas,monospace"
              :fill="c.highlight === 'sub' ? '#b91c1c' : '#374151'"
              @click="emit('note-click', c)" style="cursor:pointer">{{ c.tab }}</text>
        <text :x="c.x + 6" :y="12" font-size="13" :fill="breathColor(c)"
              @click="emit('note-click', c)">{{ breathArrow(c) }}</text>
        <text v-if="c.slide" :x="c.x + (c.w - 2) - 8" :y="12" font-size="11"
              fill="#9333ea" @click="emit('note-click', c)">滑</text>
        <text v-if="c.bend > 0" :x="c.x + (c.w - 2) / 2" :y="68" text-anchor="middle"
              font-size="11" fill="#b45309">弯{{ c.bend }}</text>
      </g>
      <g v-for="(b, i) in sheet.barlines" :key="'b' + i">
        <line :x1="PAD + b * SCALE" y1="10" :x2="PAD + b * SCALE" y2="78"
              stroke="#d1d5db" stroke-width="1" />
      </g>
      <g v-for="(ch, i) in sheet.chords" :key="'c' + i">
        <text :x="PAD + ch.start * SCALE + 4" :y="92" font-size="12"
              font-weight="600" fill="#059669">{{ ch.label }}</text>
      </g>
    </svg>
  </div>
  <div style="font-size:12.5px;color:var(--text-faint);margin-top:6px">
    ↑ 吹 · ↓ 吸 · 滑=滑键 · 弯N=下弯 N 半音 · 黄=弯音点 · 红=改音点 · 灰=八度移位
  </div>
</template>
