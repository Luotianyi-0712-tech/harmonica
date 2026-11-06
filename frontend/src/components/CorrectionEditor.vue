<script setup>
import { computed, ref, watch } from 'vue'
import { noteName } from '../review/store.js'

const props = defineProps({
  result: { type: Object, default: null },
  mode: { type: String, default: 'score' },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['apply', 'cancel'])

const rows = ref([])
const dirty = ref(false)

function sourceRows(result) {
  if (!result) return []
  if (props.mode === 'melody') {
    return (result.melody || []).map((n) => ({
      event_id: n.event_id || `m-${n.index}`, index: n.index,
      measure: n.measure, midi: n.midi, beats: Number(n.duration ?? n.beats ?? 1),
      start: Number(n.start || 0), kind: 'note', confidence: n.confidence ?? 1,
    }))
  }
  const melody = result.melody || []
  const startById = new Map(melody.map((m) => [m.event_id, m.start]))
  return (result.events || []).map((e, i) => ({
    event_id: e.event_id || `e-${e.index}`, index: e.index,
    measure: e.measure, midi: e.midi, beats: Number(e.beats ?? e.duration ?? 1),
    start: Number(e.start ?? startById.get(e.event_id) ?? 0), kind: e.kind || 'note',
    confidence: e.confidence ?? 1,
    degree: e.degree, acc: e.acc, oct: e.oct,
  }))
}

function reset() {
  rows.value = sourceRows(props.result)
  dirty.value = false
}
watch(() => props.result?.result_id, reset, { immediate: true })

function mark() { dirty.value = true }

function shift(row, semitones) {
  if (row.midi == null) return
  row.midi = Math.max(12, Math.min(108, Number(row.midi) + semitones))
  dirty.value = true
}

function setDuration(row, value) {
  row.beats = Math.max(0.0625, Number(value) || 0.25)
  dirty.value = true
}

function toggleRest(row) {
  if (row.kind === 'rest') {
    row.kind = 'note'
    row.midi = row.midi || 60
  } else {
    row.kind = 'rest'
    row.midi = null
  }
  dirty.value = true
}

function removeRow(index) {
  rows.value.splice(index, 1)
  dirty.value = true
}

function buildPatch() {
  const events = rows.value.map((row, i) => ({
    event_id: row.event_id || `edit-${i}`,
    index: i,
    kind: row.kind,
    midi: row.kind === 'rest' ? null : Number(row.midi),
    beats: Number(row.beats),
    start: Number(row.start || 0),
    measure: Number(row.measure || 1),
  }))
  const clone = JSON.parse(JSON.stringify(props.result?.score || {}))
  if (clone.voices?.length) {
    clone.voices[0].notes = events
      .filter((e) => e.kind !== 'rest')
      .map((e, i) => ({
        id: e.event_id || `edit-${i}`, midi: e.midi, start: e.start,
        duration: e.beats, measure: e.measure, voice_index: 0,
        tie_to_next: false, tie_from_prev: false, is_rest: false, confidence: 1,
      }))
  }
  return { score: clone, events }
}

function apply() {
  if (props.busy || !dirty.value) return
  emit('apply', buildPatch())
  dirty.value = false
}
</script>

<template>
  <section class="card correction" data-testid="correction-editor">
    <header class="correction-head">
      <div>
        <h2>人工校正 <span v-if="mode === 'melody'" class="mode-chip">旋律表</span></h2>
        <p>改音高 / 时值 / 休止后只重渲染，不重跑 OCR 或音频。</p>
      </div>
      <span class="dirty-chip" :data-dirty="dirty">{{ dirty ? '未应用' : '已同步' }}</span>
    </header>

    <div class="correction-table-wrap">
      <table class="correction-table">
        <thead>
          <tr>
            <th>#</th><th>小节</th><th>音</th><th>时值</th><th>置信</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in rows" :key="row.event_id || index"
              :class="{ rest: row.kind === 'rest', low: Number(row.confidence) < 0.6 }">
            <td class="idx">{{ index + 1 }}</td>
            <td><input v-model.number="row.measure" type="number" min="1" max="999" @input="mark" /></td>
            <td class="pitch-cell">
              <template v-if="row.kind !== 'rest'">
                <span class="note-name">{{ noteName(row.midi) }}</span>
                <input v-model.number="row.midi" type="number" min="12" max="108" @input="mark" />
                <span class="shift-btns">
                  <button class="ghost tiny" type="button" title="低八度" @click="shift(row, -12)">-12</button>
                  <button class="ghost tiny" type="button" title="高八度" @click="shift(row, 12)">+12</button>
                </span>
              </template>
              <span v-else class="rest-label">休止</span>
            </td>
            <td class="dur-cell">
              <input v-model.number="row.beats" type="number" min="0.0625" max="16" step="0.125" @input="mark" />
              <button class="ghost tiny" type="button" @click="setDuration(row, 0.5)">½</button>
              <button class="ghost tiny" type="button" @click="setDuration(row, 1)">1</button>
              <button class="ghost tiny" type="button" @click="setDuration(row, 2)">2</button>
            </td>
            <td>
              <span class="confidence" :data-low="Number(row.confidence) < 0.6">
                {{ Math.round(Number(row.confidence || 1) * 100) }}%
              </span>
            </td>
            <td class="row-actions">
              <button class="ghost tiny" type="button" @click="toggleRest(row)">
                {{ row.kind === 'rest' ? '设为音' : '设为休止' }}
              </button>
              <button class="ghost tiny danger" type="button" title="删除" @click="removeRow(index)">删</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="!rows.length" class="correction-empty">没有可编辑的音符。</p>
    </div>

    <footer class="correction-actions">
      <button class="ghost" type="button" @click="reset">撤销本地修改</button>
      <button class="ghost" type="button" @click="emit('cancel')">收起</button>
      <button class="primary" type="button" data-testid="correction-apply"
              :disabled="busy || !dirty" @click="apply">
        {{ busy ? '重渲染中…' : '应用修改并转换' }}
      </button>
    </footer>
  </section>
</template>

<style scoped>
.correction { padding: 14px 16px; }
.correction-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 8px; }
.correction-head h2 { font-size: 14px; margin: 0; color: #064e3b; }
.correction-head p { font-size: 11.5px; color: var(--text-faint); }
.mode-chip { font-size: 10px; background: var(--accent-pale); color: var(--accent-strong); border-radius: 4px; padding: 1px 6px; }
.dirty-chip { font-size: 10.5px; color: var(--text-faint); border: 1px solid var(--border); border-radius: 999px; padding: 1px 8px; }
.dirty-chip[data-dirty="true"] { color: #92400e; background: var(--warn-pale); border-color: #fde68a; }
.correction-table-wrap { overflow: auto; }
.correction-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.correction-table th { text-align: left; color: var(--text-faint); font-weight: 600; padding: 5px 6px; border-bottom: 1px solid var(--border); white-space: nowrap; }
.correction-table td { padding: 4px 6px; border-bottom: 1px solid #f1f5f4; vertical-align: middle; }
.correction-table tr.low { background: #fffaf0; }
.correction-table tr.rest { background: #f8faf9; color: var(--text-faint); }
.idx { color: var(--text-faint); font-family: ui-monospace, monospace; }
.pitch-cell { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; min-width: 210px; }
.note-name { font-family: ui-monospace, monospace; font-weight: 700; min-width: 34px; }
.correction-table input { width: 66px; padding: 3px 5px; font-size: 12px; }
.dur-cell { min-width: 170px; }
.shift-btns { display: inline-flex; gap: 2px; }
.confidence { font-size: 11px; color: var(--accent-strong); }
.confidence[data-low="true"] { color: #b45309; background: var(--warn-pale); border-radius: 4px; padding: 1px 5px; }
.row-actions { display: flex; gap: 3px; flex-wrap: wrap; }
.ghost.tiny { padding: 2px 6px; font-size: 10.5px; }
.danger:hover { border-color: var(--danger); color: var(--danger); }
.correction-empty { padding: 18px; text-align: center; color: var(--text-faint); }
.correction-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
@media (max-width: 700px) {
  .correction { padding: 12px; }
  .correction-table { min-width: 620px; }
  .correction-actions { justify-content: stretch; }
  .correction-actions button { flex: 1; }
}
</style>
