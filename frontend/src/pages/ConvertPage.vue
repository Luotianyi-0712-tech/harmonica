<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiConvert, apiMidi, apiSamples, buildConvertForm, downloadBlob } from '../api.js'
import ErrorCard from '../components/ErrorCard.vue'
import { buildSheet, svgString, svgToPng, tabText } from '../sheet/layout.js'
import SheetView from '../sheet/SheetView.vue'
import ReviewPanel from '../review/ReviewPanel.vue'
import { usePlayer } from '../synth/usePlayer.js'
import {
  allConfirmed, buildReviewItems, pendingCount, reviewReducer, unresolvedMarkers,
} from '../review/store.js'

const samples = ref([])
const sampleId = ref('')
const fileInput = ref(null)
const fileName = ref('')
const result = ref(null)
const sheet = ref(null)
const loading = ref(false)
const error = ref(null)
const selectedNote = ref(null)
const reviewItems = ref([])
const lastInput = ref({ file: null, text: null, fmt: null })
const busy = ref(false)

const keys = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']

const options = ref({
  backend: 'chromatic',
  bend_level: 'L2',
  overblow: false,
  transpose_semitones: 0,
  apply_key_adaptation: '',
  suggest_adaptation: false,
  chosen_voice: -1,
  include_accompaniment: false,
})

const confirmed = computed(() => allConfirmed(reviewItems.value))
const pending = computed(() => pendingCount(reviewItems.value))

const player = usePlayer()

function timbreVariant() {
  return options.value.backend === 'diatonic' ? 'ten-hole' : 'chromatic'
}

function playAll() {
  if (player.playing.value) {
    player.stop()
    return
  }
  player.playSequence(result.value.melody, timbreVariant(), () => {})
}

function onNoteClick(cell) {
  selectedNote.value = cell
  if (cell.midi != null) player.playNote(cell.midi, timbreVariant())
}

onMounted(async () => {
  try {
    const body = await apiSamples()
    samples.value = body.samples || []
    if (samples.value.length) sampleId.value = samples.value[0].id
  } catch (e) {
    error.value = { message: e.message }
  }
})

function pickFile(e) {
  const f = e.target.files && e.target.files[0]
  fileName.value = f ? f.name : ''
  sampleId.value = ''
}

async function run(file = null, text = null, fmt = null) {
  loading.value = true
  error.value = null
  selectedNote.value = null
  lastInput.value = { file, text, fmt }
  try {
    const fd = buildConvertForm({ file, text, fmt, options: options.value })
    result.value = await apiConvert(fd)
    sheet.value = buildSheet(result.value)
    reviewItems.value = buildReviewItems(result.value)
  } catch (e) {
    result.value = null
    sheet.value = null
    reviewItems.value = []
    error.value = { message: e.message, code: e.code || '' }
  } finally {
    loading.value = false
  }
}

async function loadSample() {
  if (!sampleId.value) return
  const s = samples.value.find((x) => x.id === sampleId.value)
  if (!s) return
  const res = await fetch(`/examples/${s.filename}`)
  const blob = await res.blob()
  run(blob, null, s.format)
}

function uploadFile() {
  const f = fileInput.value && fileInput.value.files && fileInput.value.files[0]
  if (f) run(f, null, null)
}

function voiceOptions() {
  const n = result.value ? result.value.voice_count : 0
  const list = [{ value: -1, label: '默认（最高声部）' }]
  for (let i = 0; i < n; i++) list.push({ value: i, label: `声部 ${i + 1}` })
  return list
}

function reviewAction(type, id, midi) {
  reviewItems.value = reviewReducer(reviewItems.value, { type, id, midi })
}

function locate(measure) {
  const cell = sheet.value?.cells.find((c) => c.measure === measure)
  if (cell) selectedNote.value = cell
}

async function copyText() {
  const markers = unresolvedMarkers(reviewItems.value, result.value)
  const text = [tabText(result.value), ...markers].join('\n')
  await navigator.clipboard.writeText(text)
  busy.value = '已复制文本 tab'
}

async function exportPng() {
  const blob = await svgToPng(svgString(sheet.value))
  downloadBlob(blob, 'harp-tab.png')
  busy.value = '已下载 PNG'
}

async function exportMidi() {
  const fd = buildConvertForm({
    file: lastInput.value.file,
    text: lastInput.value.text,
    fmt: lastInput.value.fmt,
    options: options.value,
  })
  const blob = await apiMidi(fd)
  downloadBlob(blob, 'harp-tab.mid')
  busy.value = '已下载 MIDI'
}
</script>

<template>
  <div class="card">
    <h2>钢琴·吉他谱 → 口琴谱</h2>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-bottom:14px">
      <label class="field">示例曲库
        <select v-model="sampleId">
          <option v-for="s in samples" :key="s.id" :value="s.id">{{ s.title }}（{{ s.format }}）</option>
        </select>
      </label>
      <button class="primary" @click="loadSample">加载示例</button>
      <span style="color:var(--text-faint);font-size:13px">或</span>
      <input ref="fileInput" type="file" accept=".musicxml,.xml,.mid,.midi,.abc" @change="pickFile">
      <button class="ghost" :disabled="!fileName" @click="uploadFile">上传并转换</button>
      <span v-if="fileName" style="font-size:12.5px;color:var(--text-soft)">{{ fileName }}</span>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end">
      <label class="field">目标琴
        <select v-model="options.backend">
          <option value="chromatic">半音阶（12 孔 C）</option>
          <option value="diatonic">十孔（里希特）</option>
          <option value="tremolo">复音（双簧片）</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">弯音等级
        <select v-model="options.bend_level">
          <option value="L2">L2 扩展标准弯音（默认）</option>
          <option value="L1">L1 官方保底弯音</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.overblow"> 启用超吹（L3）
      </label>
      <label class="field">转调（半音）
        <select v-model="options.transpose_semitones">
          <option :value="0">不转调（保持原调）</option>
          <option :value="2">+2（C→D）</option>
          <option :value="4">+4（C→E）</option>
          <option :value="5">+5（C→F）</option>
          <option :value="-2">-2（C→降B）</option>
          <option :value="7">+7（C→G）</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">换琴/换把位（音高不变）
        <select v-model="options.apply_key_adaptation">
          <option value="">不换琴（C 琴第 1 把位）</option>
          <option v-for="k in keys" :key="k" :value="k">{{ k }} 调琴照吹</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.suggest_adaptation"> 显示换琴/把位建议
      </label>
      <label class="field" v-if="result">旋律声部
        <select v-model="options.chosen_voice">
          <option v-for="v in voiceOptions()" :key="v.value" :value="v.value">{{ v.label }}</option>
        </select>
      </label>
      <label class="check">
        <input type="checkbox" v-model="options.include_accompaniment"> 加入伴奏声部
      </label>
    </div>
  </div>

  <ErrorCard v-if="error" :message="error.message" :code="error.code" />

  <div v-if="loading" class="loading">转换中…</div>

  <div v-else-if="result && sheet" class="card">
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:10px">
      <h2 style="margin:0;flex:1">{{ result.key_label }} · {{ result.harp_note }}</h2>
      <button class="ghost" @click="copyText" :disabled="!confirmed">复制文本 tab</button>
      <button class="ghost" @click="exportPng" :disabled="!confirmed">下载 PNG</button>
      <button class="ghost" @click="exportMidi" :disabled="!confirmed">下载 MIDI</button>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-bottom:12px;
                padding:10px 12px;background:var(--surface-alt);border-radius:var(--radius)">
      <button class="primary" @click="playAll">
        {{ player.playing.value ? '停止' : '播放整曲' }}
      </button>
      <label class="field" style="flex-direction:row;align-items:center;gap:8px;font-size:13px">
        速度
        <input type="range" min="40" max="180" step="4" v-model.number="player.tempo.value"
               style="width:120px">
        <span style="color:var(--text-faint)">{{ player.tempo.value }}</span>
      </label>
      <label class="check">
        <input type="checkbox" v-model="player.metronome.value"> 节拍器
      </label>
      <span style="font-size:12.5px;color:var(--text-faint)">点击谱面任意音可单独试听（{{ timbreVariant() === 'ten-hole' ? '十孔音色' : '半音阶音色' }}）</span>
    </div>
    <SheetView :sheet="sheet" :playing-index="player.currentIndex.value" @note-click="onNoteClick" />
    <div v-if="selectedNote" style="font-size:13px;color:var(--text-soft);margin-top:6px">
      当前选中：{{ selectedNote.name }}（{{ selectedNote.tab }}）
    </div>
    <div v-if="busy" style="font-size:13px;color:var(--accent-strong);margin-top:6px">{{ busy }}</div>
    <div v-if="result.warnings.length" style="margin-top:12px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in result.warnings" :key="i">警告：{{ w }}</div>
    </div>
    <div v-if="result.suggestions.length" style="margin-top:8px;font-size:13px;color:var(--accent-strong)">
      <div v-for="(s, i) in result.suggestions" :key="i">建议：{{ s }}</div>
    </div>
  </div>

  <div v-else class="empty-state">选择示例曲库中的曲子，或上传 MusicXML / MIDI / ABC 乐谱开始转换</div>

  <ReviewPanel v-if="result && reviewItems.length"
               :items="reviewItems" :confirmed="confirmed" :pending="pending"
               @accept="reviewAction('accept', $event)"
               @reject="reviewAction('reject', $event)"
               @replace="reviewAction('replace', $event[0], $event[1])"
               @locate="locate" />
</template>
