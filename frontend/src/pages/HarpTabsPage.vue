<script setup>
import { computed, ref } from 'vue'
import { apiConvertTab, downloadBlob } from '../api.js'
import ErrorCard from '../components/ErrorCard.vue'
import { buildSheet, svgString, svgToPng, tabText } from '../sheet/layout.js'
import SheetView from '../sheet/SheetView.vue'
import ReviewPanel from '../review/ReviewPanel.vue'
import { usePlayer } from '../synth/usePlayer.js'
import {
  allConfirmed, buildReviewItems, pendingCount, reviewReducer, unresolvedMarkers,
} from '../review/store.js'

const text = ref('1b 2d 3d-2 4b | 5d 6b 7d 8b')
const fmt = ref('auto')
const result = ref(null)
const sheet = ref(null)
const loading = ref(false)
const error = ref(null)
const reviewItems = ref([])
const selectedNote = ref(null)
const busy = ref('')
const lastPayload = ref(null)

const keys = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']

const options = ref({
  backend: 'chromatic',
  bend_level: 'L2',
  overblow: false,
  transpose_semitones: 0,
  apply_key_adaptation: '',
  suggest_adaptation: false,
})

const confirmed = computed(() => allConfirmed(reviewItems.value))
const pending = computed(() => pendingCount(reviewItems.value))

const player = usePlayer()

function timbreVariant() {
  return options.value.backend === 'diatonic' ? 'ten-hole' : 'chromatic'
}

async function run() {
  loading.value = true
  error.value = null
  player.stop()
  const payload = { text: text.value, fmt: fmt.value, options: { ...options.value } }
  lastPayload.value = payload
  try {
    result.value = await apiConvertTab(payload)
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

function playAll() {
  if (player.playing.value) {
    player.stop()
    return
  }
  player.playSequence(result.value.melody, timbreVariant())
}

function onNoteClick(cell) {
  selectedNote.value = cell
  if (cell.midi != null) player.playNote(cell.midi, timbreVariant())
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
  await navigator.clipboard.writeText([tabText(result.value), ...markers].join('\n'))
  busy.value = '已复制文本 tab'
}

async function exportPng() {
  const blob = await svgToPng(svgString(sheet.value))
  downloadBlob(blob, 'harp-tab.png')
  busy.value = '已下载 PNG'
}

async function exportMidi() {
  const blob = await apiMidiTab(lastPayload.value)
  downloadBlob(blob, 'harp-tab.mid')
  busy.value = '已下载 MIDI'
}

async function apiMidiTab(payload) {
  const res = await fetch('/api/midi-tab', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.message || `请求失败（${res.status}）`)
  }
  return res.blob()
}
</script>

<template>
  <div class="card">
    <h2>口琴谱互转</h2>
    <p style="font-size:13px;color:var(--text-soft);margin-bottom:10px">
      粘贴一种口琴的 tab（如 <code>1b 2d 3d-2</code>、<code>4B 7D 3d-2</code>）或音名谱
      （如 <code>C4 D4 E4</code>），转换成其他琴型与调性。
    </p>
    <textarea v-model="text" rows="4" spellcheck="false"
              style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:13.5px"
              placeholder="1b 2d 3d-2 4b | 5d 6b 7d 8b"></textarea>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-top:12px">
      <label class="field">输入格式
        <select v-model="fmt">
          <option value="auto">自动识别</option>
          <option value="ten-hole">十孔 tab</option>
          <option value="chromatic">半音阶 tab</option>
          <option value="note-names">音名谱</option>
        </select>
      </label>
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
      <button class="primary" @click="run">解析并转换</button>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-top:14px;
                padding-top:14px;border-top:1px solid var(--border)">
      <span style="font-size:13px;color:var(--text-faint)">两种独立操作（音高平移 ≠ 换琴照吹）：</span>
      <label class="field">转调（音高平移 + 重写调号）
        <select v-model="options.transpose_semitones">
          <option :value="0">不转调</option>
          <option :value="2">+2（C→D）</option>
          <option :value="4">+4（C→E）</option>
          <option :value="5">+5（C→F）</option>
          <option :value="-2">-2（C→降B）</option>
          <option :value="7">+7（C→G）</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">换琴/换把位（音高不变，仅换指法）
        <select v-model="options.apply_key_adaptation">
          <option value="">不换琴（C 琴第 1 把位）</option>
          <option v-for="k in keys" :key="k" :value="k">{{ k }} 调琴照吹</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.suggest_adaptation"> 显示换琴/把位建议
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
    </div>
    <SheetView :sheet="sheet" :playing-index="player.currentIndex.value" @note-click="onNoteClick" />
    <div v-if="result.warnings.length" style="margin-top:12px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in result.warnings" :key="i">警告：{{ w }}</div>
    </div>
    <div v-if="result.suggestions.length" style="margin-top:8px;font-size:13px;color:var(--accent-strong)">
      <div v-for="(s, i) in result.suggestions" :key="i">建议：{{ s }}</div>
    </div>
  </div>

  <div v-else class="empty-state">粘贴 tab 或音名谱，选择目标琴型与调性，点击「解析并转换」</div>

  <ReviewPanel v-if="result && reviewItems.length"
               :items="reviewItems" :confirmed="confirmed" :pending="pending"
               @accept="reviewAction('accept', $event)"
               @reject="reviewAction('reject', $event)"
               @replace="reviewAction('replace', $event[0], $event[1])"
               @locate="locate" />
</template>
