<script setup>
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps({
  layout: { type: Object, default: null },
  pages: { type: Array, default: () => [] },
  currentIndex: { type: Number, default: -1 },
  selectedIndex: { type: Number, default: -1 },
  zoom: { type: String, default: 'fit' },
})
const emit = defineEmits(['select', 'note-click'])

const pageIndex = ref(0)
const scrollEl = ref(null)
const pageList = computed(() => (props.pages && props.pages.length ? props.pages : (props.layout ? [props.layout] : [])))
const activeDoc = computed(() => pageList.value[pageIndex.value] || props.layout || null)
const page = computed(() => activeDoc.value?.page || { width: 2480, height: 3508 })
const viewBox = computed(() => `0 0 ${page.value.width} ${page.value.height}`)
const hitboxes = computed(() => activeDoc.value?.hitboxes || [])
const activeIndex = computed(() => (props.currentIndex >= 0 ? props.currentIndex : props.selectedIndex))
const activeBox = computed(() => hitboxes.value.find((h) => h.event_index === activeIndex.value) || null)
const pages = computed(() => activeDoc.value?.meta?.pages || pageList.value.length || 1)
const pageNo = computed(() => activeDoc.value?.meta?.page || pageIndex.value + 1)

watch(() => pageList.value.length, () => { pageIndex.value = 0 })
watch(pageIndex, () => {
  nextTick(() => {
    if (scrollEl.value) {
      scrollEl.value.scrollLeft = 0
      scrollEl.value.scrollTop = 0
    }
  })
})
watch(activeIndex, (idx) => {
  if (idx < 0) return
  const found = pageList.value.findIndex((p) => (p.hitboxes || []).some((h) => h.event_index === idx))
  if (found >= 0 && found !== pageIndex.value) pageIndex.value = found
})

function textAnchor(item) {
  // Layout items carry the authoritative alignment (title=middle,
  // composer/page=end, meta/footer=start|end). Only fall back to class when
  // an older layout omits it.
  if (item.align === 'start' || item.align === 'middle' || item.align === 'end') {
    return item.align
  }
  if (['meta', 'footer'].includes(item.class)) return 'end'
  if (['digit', 'acc'].includes(item.class)) return 'middle'
  return 'start'
}

function clampPath(item) {
  return `M ${item.x1} ${item.y1} Q ${item.cx} ${item.cy} ${item.x2} ${item.y2}`
}

function selectHit(box) {
  if (box && box.event_index != null) {
    emit('select', box.event_index)
    emit('note-click', box.event_index)
  }
}
</script>

<template>
  <div class="jianpu-canvas" :class="`zoom-${zoom}`" data-testid="jianpu-canvas">
    <div v-if="!activeDoc" class="canvas-empty">
      <strong>简谱布局尚未就绪</strong>
      <span>M3 layout JSON 返回后，这里会按 300dpi A4 坐标绘制。</span>
    </div>
    <div v-else class="canvas-scroll" ref="scrollEl">
      <svg :viewBox="viewBox" role="img" aria-label="标准简谱谱面" data-testid="jianpu-svg"
           preserveAspectRatio="xMidYMin meet">
        <rect :width="page.width" :height="page.height" fill="#ffffff" />
        <g class="jp-items">
          <template v-for="(item, i) in activeDoc.items" :key="i">
            <text v-if="item.type === 'text'" :x="item.x" :y="item.y"
                  :font-size="item.size || 36" :text-anchor="textAnchor(item)"
                  :class="['jp-item', `jp-${item.class || 'text'}`]">{{ item.text }}</text>
            <circle v-else-if="item.type === 'dot'" :cx="item.cx" :cy="item.cy"
                    :r="item.r || 6" :class="['jp-item', `jp-${item.class || 'dot'}`]" />
            <line v-else-if="item.type === 'line'" :x1="item.x1" :y1="item.y1"
                  :x2="item.x2" :y2="item.y2" :stroke-width="item.width || 2"
                  :class="['jp-item', `jp-${item.class || 'line'}`]" />
            <path v-else-if="item.type === 'arc'" :d="clampPath(item)"
                  fill="none" stroke-width="3" :class="['jp-item', `jp-${item.class || 'arc'}`]" />
            <line v-else-if="item.type === 'barline'" :x1="item.x" :y1="item.y1"
                  :x2="item.x" :y2="item.y2" stroke-width="3" class="jp-item jp-barline" />
            <text v-else-if="item.type === 'tuplet'" :x="item.x" :y="item.y"
                  font-size="40" text-anchor="middle" class="jp-item jp-tuplet">{{ item.text }}</text>
          </template>
        </g>

        <rect v-if="activeBox" :x="activeBox.x - 4" :y="activeBox.y - 4"
              :width="activeBox.w + 8" :height="activeBox.h + 8" rx="10"
              class="jp-active-box" :class="{ playing: currentIndex >= 0 }" />

        <rect v-for="box in hitboxes" :key="`hit-${box.event_index}`"
              :x="box.x" :y="box.y" :width="box.w" :height="box.h"
              class="jp-hit" :class="{ active: box.event_index === activeIndex }"
              role="button" tabindex="0" :aria-label="`第 ${box.event_index + 1} 个音`"
              @click="selectHit(box)" @keydown.enter.prevent="selectHit(box)"
              @keydown.space.prevent="selectHit(box)" />
      </svg>
    </div>
    <div v-if="activeDoc" class="canvas-foot">
      <span class="page-nav">
        <button type="button" class="ghost" :disabled="pageIndex <= 0"
                @click="pageIndex -= 1">上一页</button>
        <span>第 {{ pageNo }} / {{ pages }} 页</span>
        <button type="button" class="ghost" :disabled="pageIndex >= pageList.length - 1"
                @click="pageIndex += 1">下一页</button>
        <span>· A4 300dpi · 点击谱面音符可试听/定位</span>
      </span>
      <span class="legend"><i class="legend-play"></i> 播放中 <i class="legend-select"></i> 选中</span>
    </div>
  </div>
</template>

<style scoped>
.jianpu-canvas { border: 1px solid var(--border); border-radius: 12px; background: #fff; overflow: hidden; }
.canvas-scroll { overflow: auto; max-height: 74vh; background: #fff; }
.zoom-fit svg { width: 100%; min-width: 720px; height: auto; display: block; }
.zoom-100 svg { width: 1240px; height: auto; display: block; }
.canvas-empty { display: grid; gap: 4px; text-align: center; padding: 44px 18px; color: var(--text-faint); font-size: 13px; }
.canvas-empty strong { color: var(--text-soft); }
.canvas-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 12px; font-size: 11px; color: var(--text-faint); border-top: 1px solid var(--border); background: #fcfefd; }
.page-nav { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.page-nav .ghost { padding: 2px 8px; font-size: 11px; }
.legend { display: inline-flex; align-items: center; gap: 6px; }
.legend-play, .legend-select { width: 10px; height: 10px; border-radius: 3px; display: inline-block; margin-left: 4px; }
.legend-play { background: rgba(16, 185, 129, .25); border: 1px solid #10b981; }
.legend-select { background: rgba(37, 99, 235, .12); border: 1px solid #2563eb; }
:deep(.jp-digit), :deep(.jp-acc), :deep(.jp-dash), :deep(.jp-tuplet) { fill: #111827; font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif; }
:deep(.jp-header) { fill: #064e3b; font-family: "Noto Sans CJK SC", "PingFang SC", sans-serif; font-weight: 700; }
:deep(.jp-meta), :deep(.jp-footer) { fill: #6b7280; font-family: "Noto Sans CJK SC", "PingFang SC", sans-serif; }
:deep(.jp-octave), :deep(.jp-dot) { fill: #111827; }
:deep(.jp-beam), :deep(.jp-dash), :deep(.jp-tie) { stroke: #111827; }
:deep(.jp-barline) { stroke: #374151; }
.jp-hit { fill: transparent; cursor: pointer; }
.jp-hit:hover { fill: rgba(16, 185, 129, .07); }
.jp-hit:focus-visible { outline: none; fill: rgba(16, 185, 129, .12); }
.jp-active-box { fill: rgba(37, 99, 235, .08); stroke: #2563eb; stroke-width: 3; pointer-events: none; }
.jp-active-box.playing { fill: rgba(16, 185, 129, .12); stroke: #10b981; }
@media (max-width: 700px) {
  .canvas-scroll { max-height: 58vh; }
  .canvas-foot { font-size: 10px; flex-direction: column; align-items: flex-start; }
}
</style>
