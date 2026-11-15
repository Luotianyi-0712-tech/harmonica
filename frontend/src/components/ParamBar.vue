<script setup>
import { computed } from 'vue'
import { BACKENDS, KEYS, TRANSPOSE_OPTIONS } from '../constants.js'

const props = defineProps({
  options: { type: Object, required: true },
  compact: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  voices: { type: Array, default: () => [] },
  // Optional ranked hints from the backend (`engine.melody.voice_hints`):
  // [{ index, name, score, labels: ['percussion'|'bass'|'accompaniment'], auto }].
  // Missing/partial hints fall back to a local approximation below, so the
  // picker still works when the payload only carries names + notes.
  voiceHints: { type: Array, default: () => [] },
})
const emit = defineEmits(['change'])

function set(key, value) {
  if (props.disabled) return
  emit('change', { [key]: value })
}

function onNumber(key, event) {
  set(key, Number(event.target.value) || 0)
}

// ---------------------------------------------------------------------------
// Melody voice hints (mirror of engine/melody.py wording, kept tiny on purpose)
// ---------------------------------------------------------------------------
const PERCUSSION_RE = /mallet|percussion|glock|xyloph|vibraph|marimba|bell|chime|timpani|cymbal|triangle|钟琴|钢片琴|木琴|马林巴|颤音琴|打击/i
const BASS_RE = /bass|tuba|contrabass|低音|贝斯|大号/i
const ACCOMP_RE = /accomp|chord|pad|harmony|rhythm|伴奏|和弦|rhodes|sound 2|钢琴 2/i
const MELODY_RE = /melody|vocal|voice|lead|solo|主旋律|旋律|人声/i
const PERCUSSION_PROGRAMS = new Set([8, 9, 10, 11, 12, 13, 14, 15, 112, 113, 114, 115, 116, 117, 118, 119])
const BASS_PROGRAMS = new Set([32, 33, 34, 35, 36, 37, 38, 39, 43, 58])
const LABEL_TEXT = { percussion: '打击乐', bass: '低音', accompaniment: '伴奏' }

function localStats(voice) {
  const notes = (voice.notes || []).filter((n) => !n.is_rest)
  if (!notes.length) return { notes: 0, mono: 0, mean: 0 }
  const onsets = new Set(notes.map((n) => Math.round((n.start || 0) * 1000)))
  const mean = notes.reduce((sum, n) => sum + (n.midi || 0), 0) / notes.length
  return { notes: notes.length, mono: onsets.size / notes.length, mean }
}

function localScore(voice, stats) {
  if (!stats.notes) return -Infinity
  const name = voice.name || ''
  let score = 2.5 * stats.mono + 0.035 * Math.min(stats.mean, 81) +
    0.15 * Math.log1p(stats.notes)
  if (stats.mono >= 0.6 && MELODY_RE.test(name)) score += 2.5
  if (PERCUSSION_RE.test(name) || PERCUSSION_PROGRAMS.has(voice.program)) score -= 3
  if (BASS_RE.test(name)) score -= 1.5
  if (ACCOMP_RE.test(name)) score -= 1
  return score
}

function localLabels(voice, stats) {
  const name = voice.name || ''
  const labels = []
  if (PERCUSSION_RE.test(name) || PERCUSSION_PROGRAMS.has(voice.program)) labels.push('percussion')
  if (BASS_RE.test(name) || BASS_PROGRAMS.has(voice.program) || (stats.notes && stats.mean < 52)) labels.push('bass')
  if (!stats.notes || stats.mono < 0.6 || ACCOMP_RE.test(name)) labels.push('accompaniment')
  return labels
}

const hintsByIndex = computed(() => {
  const raw = props.voiceHints || []
  const byIndex = new Map()
  raw.forEach((hint, position) => {
    if (!hint) return
    const idx = Number.isInteger(hint.index) ? hint.index : position
    byIndex.set(idx, hint)
  })
  return byIndex
})

// Voices in display order (best first). Values stay the original index so the
// `chosen_voice` contract is untouched.
const rankedVoices = computed(() => {
  const hints = hintsByIndex.value
  const rows = props.voices.map((voice, index) => {
    const hint = hints.get(index) || {}
    const stats = localStats(voice)
    const labels = Array.isArray(hint.labels) && hint.labels.length
      ? hint.labels
      : localLabels(voice, stats)
    const score = Number.isFinite(hint.score) ? hint.score : localScore(voice, stats)
    return { index, name: voice.name || `声部 ${index + 1}`, labels, score, auto: hint.auto === true }
  })
  rows.sort((a, b) => (b.score - a.score) || (a.index - b.index))
  if (rows.length && !rows.some((row) => row.auto)) rows[0].auto = true
  return rows
})

function optionLabel(row) {
  const tags = []
  if (row.auto) tags.push('自动')
  for (const label of row.labels) {
    const text = LABEL_TEXT[label]
    if (text && !tags.includes(text)) tags.push(text)
  }
  return tags.length ? `${row.name}（${tags.join('·')}）` : row.name
}
</script>

<template>
  <section class="card param-bar" :class="{ compact }" aria-label="转换参数">
    <div class="param-title">
      <h2>目标琴型</h2>
      <span class="param-note">C 半音阶只作固定基准，不会把全曲移调</span>
    </div>
    <div class="param-grid">
      <label class="field">
        <span>目标琴</span>
        <select :value="options.backend" data-testid="param-backend"
                :disabled="disabled" @change="set('backend', $event.target.value)">
          <option v-for="b in BACKENDS" :key="b.value" :value="b.value">{{ b.label }}</option>
        </select>
      </label>

      <template v-if="options.backend !== 'chromatic'">
        <label class="field">
          <span>琴调（换琴照吹）</span>
          <select :value="options.harp_key" :disabled="disabled"
                  @change="set('harp_key', $event.target.value)">
            <option v-for="k in KEYS" :key="k" :value="k">{{ k }} 调琴</option>
          </select>
        </label>
        <label class="field">
          <span>把位</span>
          <select :value="options.position" :disabled="disabled"
                  @change="set('position', Number($event.target.value))">
            <option :value="1">第 1 把位</option>
            <option :value="2">第 2 把位</option>
          </select>
        </label>
      </template>

      <template v-if="options.backend === 'diatonic'">
        <label class="field">
          <span>弯音等级</span>
          <select :value="options.bend_level" :disabled="disabled"
                  @change="set('bend_level', $event.target.value)">
            <option value="L1">L1 官方保底</option>
            <option value="L2">L2 扩展标准</option>
          </select>
        </label>
        <label class="check param-check">
          <input type="checkbox" :checked="options.overblow" :disabled="disabled"
                 @change="set('overblow', $event.target.checked)" />
          启用超吹（L3）
        </label>
      </template>

      <label class="field">
        <span>转调（改发声音高）</span>
        <select :value="options.transpose_semitones" data-testid="param-transpose"
                :disabled="disabled" @change="onNumber('transpose_semitones', $event)">
          <option v-for="t in TRANSPOSE_OPTIONS" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
      </label>

      <label v-if="voices.length > 1" class="field">
        <span>旋律声部</span>
        <select :value="options.chosen_voice ?? -1" data-testid="param-voice" :disabled="disabled"
                @change="set('chosen_voice', Number($event.target.value))">
          <option :value="-1">自动（推荐）</option>
          <option v-for="row in rankedVoices" :key="row.index" :value="row.index">
            {{ optionLabel(row) }}
          </option>
        </select>
      </label>
    </div>
  </section>
</template>

<style scoped>
.param-bar { padding: 14px 18px; }
.param-title { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.param-title h2 { font-size: 14px; margin: 0; color: #064e3b; }
.param-note { font-size: 11.5px; color: var(--text-faint); }
.param-grid { display: flex; align-items: flex-end; gap: 14px; flex-wrap: wrap; }
.param-check { padding-bottom: 7px; }
.compact .param-grid { gap: 10px; }
@media (max-width: 700px) {
  .param-bar { padding: 12px 14px; }
  .param-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .param-grid > * { min-width: 0; }
  .param-title { margin-bottom: 8px; }
  .param-note { display: none; }
}
</style>
