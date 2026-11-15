<script setup>
import { computed, ref, watch } from 'vue'
import ConversionChain from './ConversionChain.vue'
import JianpuCanvas from './JianpuCanvas.vue'
import TabRow from './TabRow.vue'
import PlaybackBar from './PlaybackBar.vue'
import ReviewPanel from './ReviewPanel.vue'
import ExportMenu from './ExportMenu.vue'
import ErrorCard from './ErrorCard.vue'
import EmptyState from './EmptyState.vue'
import Skeleton from './Skeleton.vue'
import { BACKEND_LABELS } from '../constants.js'
import { resolvePlaybackSource, usePlayer } from '../composables/usePlayer.js'

const props = defineProps({
  session: { type: Object, required: true },
  emptyTitle: { type: String, default: '还没有转换结果' },
  emptyHint: { type: String, default: '选择左侧的输入方式，结果会在这里统一呈现。' },
})
const emit = defineEmits(['open-interchange', 'error'])

const result = computed(() => props.session.result.value)
const status = computed(() => props.session.status.value)
const error = computed(() => props.session.error.value)
const reviewItems = computed(() => props.session.reviews.value)
const pending = computed(() => props.session.pending.value)
const confirmed = computed(() => props.session.confirmed.value)
const canExport = computed(() => props.session.canExport.value)
const exportReason = computed(() => props.session.exportReason.value)

const player = usePlayer()
const selectedIndex = ref(-1)
const view = ref('score')
const copied = ref('')
const textOpen = ref(false)
const KIND_LABELS = { midi: 'MIDI', musicxml: 'MusicXML', abc: 'ABC', library: '曲库', image: '图片', audio: '音频', text: '文本', file: '文件', mock: '演示' }
const variant = computed(() => result.value?.target?.backend || 'chromatic')
// Real payloads now carry `events[].start`; legacy/partial payloads fall back
// to `melody` so playback never silently collapses onto t=0 again.
const playbackEvents = computed(() => resolvePlaybackSource(result.value?.events, result.value?.melody))
const currentIndex = computed(() => player.currentIndex.value)
const targetLabel = computed(() => {
  const target = result.value?.target
  if (!target) return ''
  if (target.backend === 'chromatic') return '半音阶（12 孔 C 基准）'
  const position = target.position ? ` · 第 ${target.position} 把位` : ''
  return result.value?.harp_note || `${BACKEND_LABELS[target.backend] || target.backend}${position}`
})
const layout = computed(() => result.value?.layers?.jianpu?.layout || null)
const tabText = computed(() => result.value?.layers?.text_v2 || result.value?.layers?.tab_text || '')
const fidelity = computed(() => result.value?.fidelity || null)
const debugJson = computed(() => JSON.stringify(
  { fidelity: fidelity.value, target: result.value?.target, reviews: result.value?.reviews }, null, 2,
))
const displayTitle = computed(() => {
  const title = result.value?.score?.title
  if (title) return title
  const name = result.value?.input?.name || ''
  if (['jianpu-text', 'tab', 'note-names', 'auto', 'text', 'json'].includes(name)) return '导入的文本乐谱'
  return name.replace(/\.[^.]+$/, '') || '未命名乐谱'
})
const sourceLabel = computed(() => {
  const input = result.value?.input || props.session.source.value
  if (!input) return ''
  return [KIND_LABELS[input.kind] || input.kind, input.name, input.license].filter(Boolean).join(' · ')
})

watch(result, (value) => {
  selectedIndex.value = -1
  if (value?.score?.tempo) player.tempo.value = value.score.tempo
}, { immediate: true })

function selectEvent(index) {
  selectedIndex.value = index
  const ev = result.value?.events?.[index]
  if (ev && ev.kind !== 'rest' && ev.midi != null) player.playNote(ev.midi, variant.value)
}

function locate(measure) {
  const ev = result.value?.events?.find((e) => e.measure === measure)
  if (ev) selectEvent(ev.index)
}

function onReview(type, id, midi) {
  props.session.reviewAction(type, id, midi)
}

async function copyText() {
  try {
    await navigator.clipboard.writeText(tabText.value)
    copied.value = '已复制文本 tab'
  } catch (_) {
    copied.value = '复制失败，请手动选择文本'
  }
  setTimeout(() => { copied.value = '' }, 2200)
}

function onExportError(payload) {
  emit('error', payload)
}
</script>

<template>
  <section class="workbench" data-testid="result-workbench">
    <EmptyState v-if="!result && status === 'idle'" :title="emptyTitle" :hint="emptyHint">
      <slot name="empty-actions" />
    </EmptyState>

    <Skeleton v-else-if="!result && status === 'loading'" :lines="6" title="正在转换…" />

    <ErrorCard v-if="error && !result" :error="error" @retry="session.retry()" />

    <template v-if="result">
      <header class="wb-head">
        <div class="wb-title">
          <div class="wb-kicker">
            <span class="source-chip">{{ KIND_LABELS[result.input?.kind] || result.input?.kind || 'score' }}</span>
            <span v-if="result.mock" class="mock-chip">演示数据</span>
            <span v-if="status === 'loading'" class="loading-chip">更新中…</span>
          </div>
          <h2>{{ displayTitle }}</h2>
          <p>
            <span v-if="result.score?.composer">{{ result.score.composer }}</span>
            <span>{{ result.key_label || result.score?.key_label || '' }}</span>
            <span>{{ result.score?.meter }}</span>
            <span>♩={{ result.score?.tempo }}</span>
            <span class="source-name">{{ sourceLabel }}</span>
          </p>
        </div>
        <div class="wb-actions">
          <button class="ghost" type="button" @click="emit('open-interchange')">以此为输入</button>
          <button class="ghost" type="button" @click="copyText">复制文本</button>
          <ExportMenu :result="result" :can-export="canExport" :reason="exportReason"
                      :options="session.options" @error="onExportError" />
        </div>
      </header>

      <ErrorCard v-if="error" :error="error" @retry="session.retry()" />

      <ConversionChain :result="result" :status="status" />

      <div class="target-summary">
        <span class="target-main">{{ targetLabel }}</span>
        <span v-if="result.target?.backend !== 'chromatic' && result.harp_note" class="target-note">{{ result.harp_note }}</span>
        <span class="fidelity-chip" :data-ok="fidelity?.rhythm_exact && fidelity?.pitch_exact">
          {{ fidelity?.rhythm_exact === false ? '节奏有损' : '节奏保真' }} ·
          {{ fidelity?.pitch_exact === false ? '音高有损' : '音高保真' }}
        </span>
        <span v-if="fidelity?.lost?.length" class="fidelity-lost">{{ fidelity.lost.join('；') }}</span>
      </div>

      <div class="wb-toolbar">
        <PlaybackBar :player="player" :events="playbackEvents" :melody="result.melody"
                     :tempo="result.score?.tempo || 96"
                     :variant="variant" :disabled="status === 'loading'" @error="emit('error', $event)" />
        <div class="view-toggle" role="tablist" aria-label="谱面视图">
          <button type="button" role="tab" :aria-selected="view === 'score'"
                  :class="{ active: view === 'score' }" @click="view = 'score'">谱面</button>
          <button type="button" role="tab" :aria-selected="view === 'text'"
                  :class="{ active: view === 'text' }" @click="view = 'text'">文本</button>
        </div>
      </div>

      <div v-show="view === 'score'" class="score-area">
        <JianpuCanvas :layout="layout" :pages="result.layers?.jianpu?.pages || []"
                      :current-index="currentIndex" :selected-index="selectedIndex"
                      @select="selectEvent" @note-click="selectEvent" />
        <div v-if="!layout" class="layout-missing">
          M3 layout JSON 尚未返回，简谱画布留白；指法行与文本仍可用。
        </div>
        <TabRow :events="result.events" :current-index="currentIndex"
                :selected-index="selectedIndex" @select="selectEvent" />
      </div>

      <div v-show="view === 'text'" class="text-view">
        <div class="text-head">
          <strong>canonical tab_text</strong>
          <span>后端唯一文本格式，复制/粘贴互转均以此为准</span>
          <button class="ghost" type="button" @click="copyText">复制</button>
        </div>
        <pre>{{ tabText }}</pre>
        <p v-if="copied" class="copy-toast">{{ copied }}</p>
      </div>

      <slot name="after-score" />

      <div v-if="result.warnings?.length || result.suggestions?.length" class="notice-grid">
        <div v-if="result.warnings?.length" class="notice warn">
          <strong>警告</strong>
          <ul><li v-for="(w, i) in result.warnings" :key="i">{{ w }}</li></ul>
        </div>
        <div v-if="result.suggestions?.length" class="notice tip">
          <strong>建议</strong>
          <ul><li v-for="(s, i) in result.suggestions" :key="i">{{ s }}</li></ul>
        </div>
      </div>

      <ReviewPanel v-if="reviewItems.length" :items="reviewItems" :pending="pending"
                   :confirmed="confirmed" @accept="onReview('accept', $event)"
                   @reject="onReview('reject', $event)"
                   @replace="(id, midi) => onReview('replace', id, midi)"
                   @locate="locate" @accept-all="session.acceptAllReviews()" />

      <details class="text-details" :open="textOpen" @toggle="textOpen = $event.target.open">
        <summary>查看原始 layers / fidelity</summary>
        <pre>{{ debugJson }}</pre>
      </details>
    </template>
  </section>
</template>

<style scoped>
.workbench { display: grid; gap: 12px; min-width: 0; }
.wb-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; padding: 4px 2px 0; }
.wb-title { display: grid; gap: 2px; min-width: 0; }
.wb-kicker { display: flex; gap: 6px; align-items: center; }
.source-chip, .mock-chip, .loading-chip { font-size: 10px; border-radius: 999px; padding: 2px 8px; border: 1px solid var(--border); color: var(--text-faint); background: #fff; }
.mock-chip { background: var(--warn-pale); border-color: #fde68a; color: #92400e; }
.loading-chip { background: var(--accent-pale); border-color: var(--accent-border); color: var(--accent-strong); }
.wb-title h2 { font-size: 22px; line-height: 1.25; color: #063b2c; overflow-wrap: anywhere; }
.wb-title p { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 12px; color: var(--text-faint); }
.source-name { max-width: 42ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wb-actions { display: flex; align-items: flex-start; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.target-summary { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 11.5px; color: var(--text-faint); padding: 0 2px; }
.target-main { color: var(--text-soft); font-weight: 700; }
.target-note { max-width: 52ch; }
.fidelity-chip { border: 1px solid var(--accent-border); color: #047857; background: var(--accent-pale); border-radius: 999px; padding: 1px 8px; }
.fidelity-chip[data-ok="false"] { color: #92400e; background: var(--warn-pale); border-color: #fde68a; }
.fidelity-lost { color: #b45309; }
.wb-toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.wb-toolbar :deep(.playback-bar) { flex: 1; }
.view-toggle { display: flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: #fff; }
.view-toggle button { border: none; background: none; padding: 7px 12px; font-family: inherit; font-size: 12px; color: var(--text-soft); cursor: pointer; }
.view-toggle button.active { background: var(--accent-pale); color: var(--accent-strong); font-weight: 700; }
.score-area { display: grid; gap: 10px; }
.layout-missing { font-size: 11.5px; color: #b45309; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 8px; padding: 7px 10px; }
.text-view { border: 1px solid var(--border); border-radius: 12px; background: var(--surface); overflow: hidden; }
.text-head { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; padding: 9px 12px; border-bottom: 1px solid var(--border); background: #fcfefd; font-size: 12px; color: var(--text-soft); }
.text-head span { font-size: 11px; color: var(--text-faint); }
.text-head button { margin-left: auto; padding: 3px 10px; }
.text-view pre { margin: 0; padding: 12px; overflow: auto; font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; line-height: 1.75; color: var(--text-soft); background: #fbfdfc; }
.copy-toast { font-size: 11px; color: var(--accent-strong); padding: 0 12px 8px; }
.notice-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; }
.notice { border-radius: 10px; padding: 9px 12px; font-size: 11.5px; }
.notice ul { margin: 4px 0 0; padding-left: 18px; display: grid; gap: 2px; }
.notice.warn { background: var(--warn-pale); border: 1px solid #fde68a; color: #92400e; }
.notice.tip { background: var(--accent-pale); border: 1px solid var(--accent-border); color: #065f46; }
.text-details { font-size: 11.5px; color: var(--text-faint); }
.text-details pre { max-height: 260px; overflow: auto; background: #f8faf9; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-size: 10.5px; }
@media (max-width: 700px) {
  .wb-head { flex-direction: column; }
  .wb-actions { width: 100%; justify-content: flex-start; }
  .wb-actions :deep(.export-menu) { margin-left: auto; }
  .wb-title h2 { font-size: 19px; }
  .source-name { max-width: 100%; }
  .wb-toolbar { align-items: stretch; }
  .view-toggle { align-self: flex-end; }
}
</style>
