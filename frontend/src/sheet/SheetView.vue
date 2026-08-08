<script setup>
import { computed } from 'vue'
import { cellColors, computeLayout } from './layout.js'

const props = defineProps({
  sheet: { type: Object, required: true },
  playingIndex: { type: Number, default: -1 },
})
const emit = defineEmits(['note-click'])

const ROW1_Y = 20
const ROW2_Y = 42
const ROW3_Y = 64

const view = computed(() => computeLayout(props.sheet.cells))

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
    <svg :width="view.width" height="112" xmlns="http://www.w3.org/2000/svg">
      <g v-for="c in view.items" :key="c.index">
        <rect :x="c.x" :y="4" :width="c.w - 2" height="92" rx="4"
              :fill="cellColors(playingIndex === c.index ? 'playing' : c.highlight).fill"
              :stroke="cellColors(playingIndex === c.index ? 'playing' : c.highlight).stroke"
              :stroke-width="playingIndex === c.index ? 2 : 1" @click="emit('note-click', c)"
              style="cursor:pointer" />
        <text :x="c.x + (c.w - 2) / 2" :y="ROW1_Y" text-anchor="middle"
              font-size="14" font-weight="700" fill="#059669"
              @click="emit('note-click', c)" style="cursor:pointer">{{ c.number }}</text>
        <text :x="c.x + (c.w - 2) / 2" :y="ROW2_Y" text-anchor="middle"
              font-size="13" font-weight="600" fill="#111827"
              @click="emit('note-click', c)" style="cursor:pointer">{{ c.name }}</text>
        <text :x="c.x + (c.w - 2) / 2" :y="ROW3_Y" text-anchor="middle"
              font-size="12.5" font-family="ui-monospace,Consolas,monospace"
              :fill="c.highlight === 'sub' ? '#b91c1c' : '#374151'"
              @click="emit('note-click', c)" style="cursor:pointer">{{ c.tab }}</text>
        <text :x="c.x + 6" :y="12" font-size="13" :fill="breathColor(c)"
              @click="emit('note-click', c)">{{ breathArrow(c) }}</text>
        <text v-if="c.slide" :x="c.x + (c.w - 2) - 8" :y="12" font-size="11"
              fill="#9333ea" @click="emit('note-click', c)">滑</text>
        <text v-if="c.bend > 0" :x="c.x + (c.w - 2) / 2" :y="86" text-anchor="middle"
              font-size="11" fill="#b45309">弯{{ c.bend }}</text>
      </g>
      <g v-for="(b, i) in view.barlines" :key="'b' + i">
        <line :x1="b.x" y1="10" :x2="b.x" y2="94"
              stroke="#d1d5db" stroke-width="1" />
      </g>
      <g v-for="(ch, i) in sheet.chords" :key="'c' + i">
        <text :x="12 + ch.start * 26 + 4" :y="108" font-size="12"
              font-weight="600" fill="#059669">{{ ch.label }}</text>
      </g>
    </svg>
  </div>
  <div style="font-size:12.5px;color:var(--text-faint);margin-top:6px">
    数字谱：()低音【】高音 #升半音 ～长音（每拍一个） · ↑吹 ↓吸 · 滑=滑键 · 弯N=下弯 N 半音 · 黄=弯音点 · 红=改音点 · 灰=八度移位
  </div>
</template>
