<script setup>
import { onMounted, ref, watch } from 'vue'
import { apiConvert, apiMidi, apiSamples, buildConvertForm } from '../api.js'
import ErrorCard from '../components/ErrorCard.vue'
import SheetView from '../sheet/SheetView.vue'
import ReviewPanel from '../review/ReviewPanel.vue'
import { useSheetResult } from '../composables/useSheetResult.js'
import { KEYS, TRANSPOSE_OPTIONS } from '../constants.js'

const samples = ref([])
const sampleId = ref('')
const fileInput = ref(null)
const fileName = ref('')
const lastInput = ref({ file: null, text: null, fmt: null })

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

const rs = useSheetResult({
  convert: (opts) => apiConvert(buildConvertForm({ ...lastInput.value, options: opts })),
  midi: (opts) => apiMidi(buildConvertForm({ ...lastInput.value, options: opts })),
})

let debounceTimer = null
watch(options, () => {
  if (!lastInput.value.file && !lastInput.value.text) return
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => rs.run({ ...options.value }), 300)
}, { deep: true })

onMounted(async () => {
  try {
    const body = await apiSamples()
    samples.value = body.samples || []
    if (samples.value.length) sampleId.value = samples.value[0].id
  } catch (e) {
    rs.error.value = { message: e.message }
  }
})

function pickFile(e) {
  const f = e.target.files && e.target.files[0]
  fileName.value = f ? f.name : ''
  sampleId.value = ''
}

async function run() {
  if (!lastInput.value.file && !lastInput.value.text) return
  await rs.run({ ...options.value })
}

async function loadSample() {
  if (!sampleId.value) return
  const s = samples.value.find((x) => x.id === sampleId.value)
  if (!s) return
  const res = await fetch(`/examples/${s.filename}`)
  lastInput.value = { file: await res.blob(), text: null, fmt: s.format }
  fileName.value = s.title
  await rs.run({ ...options.value })
}

function uploadFile() {
  const f = fileInput.value && fileInput.value.files && fileInput.value.files[0]
  if (!f) return
  lastInput.value = { file: f, text: null, fmt: null }
  rs.run({ ...options.value })
}

function voiceOptions() {
  const n = rs.result.value ? rs.result.value.voice_count : 0
  const list = [{ value: -1, label: '默认（最高声部）' }]
  for (let i = 0; i < n; i++) list.push({ value: i, label: `声部 ${i + 1}` })
  return list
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
          <option v-for="t in TRANSPOSE_OPTIONS" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">换琴/换把位（音高不变）
        <select v-model="options.apply_key_adaptation">
          <option value="">不换琴（C 琴第 1 把位）</option>
          <option v-for="k in KEYS" :key="k" :value="k">{{ k }} 调琴照吹</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.suggest_adaptation"> 显示换琴/把位建议
      </label>
      <label class="field" v-if="rs.result.value">旋律声部
        <select v-model="options.chosen_voice">
          <option v-for="v in voiceOptions()" :key="v.value" :value="v.value">{{ v.label }}</option>
        </select>
      </label>
      <label class="check">
        <input type="checkbox" v-model="options.include_accompaniment"> 加入伴奏声部
      </label>
      <button class="ghost" @click="run" :disabled="!lastInput.file && !lastInput.text">重新转换</button>
    </div>
  </div>

  <ErrorCard v-if="rs.error.value" :message="rs.error.value.message" :code="rs.error.value.code" />

  <div v-if="rs.loading.value" class="loading">转换中…</div>

  <div v-else-if="rs.result.value && rs.sheet.value" class="card">
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:10px">
      <h2 style="margin:0;flex:1">{{ rs.result.value.key_label }} · {{ rs.result.value.harp_note }}</h2>
      <button class="ghost" @click="rs.copyText" :disabled="!rs.confirmed.value">复制文本 tab</button>
      <button class="ghost" @click="rs.exportPng" :disabled="!rs.confirmed.value">下载 PNG</button>
      <button class="ghost" @click="rs.exportMidi" :disabled="!rs.confirmed.value">下载 MIDI</button>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-bottom:12px;
                padding:10px 12px;background:var(--surface-alt);border-radius:var(--radius)">
      <button class="primary" @click="rs.playAll(options.backend)">
        {{ rs.player.playing.value ? '停止' : '播放整曲' }}
      </button>
      <label class="field" style="flex-direction:row;align-items:center;gap:8px;font-size:13px">
        速度
        <input type="range" min="40" max="180" step="4" v-model.number="rs.player.tempo.value"
               style="width:120px">
        <span style="color:var(--text-faint)">{{ rs.player.tempo.value }}</span>
      </label>
      <label class="check">
        <input type="checkbox" v-model="rs.player.metronome.value"> 节拍器
      </label>
      <span style="font-size:12.5px;color:var(--text-faint)">
        点击谱面任意音可单独试听；参数修改后自动重算
      </span>
    </div>
    <SheetView :sheet="rs.sheet.value" :playing-index="rs.player.currentIndex.value"
               @note-click="(c) => rs.onNoteClick(c, options.backend)" />
    <div v-if="rs.selectedNote.value" style="font-size:13px;color:var(--text-soft);margin-top:6px">
      当前选中：{{ rs.selectedNote.value.name }}（{{ rs.selectedNote.value.tab }}）
    </div>
    <div v-if="rs.busy.value" style="font-size:13px;color:var(--accent-strong);margin-top:6px">{{ rs.busy.value }}</div>
    <div v-if="rs.result.value.warnings.length" style="margin-top:12px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in rs.result.value.warnings" :key="i">警告：{{ w }}</div>
    </div>
    <div v-if="rs.result.value.suggestions.length" style="margin-top:8px;font-size:13px;color:var(--accent-strong)">
      <div v-for="(s, i) in rs.result.value.suggestions" :key="i">建议：{{ s }}</div>
    </div>
  </div>

  <div v-else class="empty-state">选择示例曲库中的曲子，或上传 MusicXML / MIDI / ABC 乐谱开始转换</div>

  <ReviewPanel v-if="rs.result.value && rs.reviewItems.value.length"
               :items="rs.reviewItems.value" :confirmed="rs.confirmed.value" :pending="rs.pending.value"
               @accept="rs.reviewAction('accept', $event)"
               @reject="rs.reviewAction('reject', $event)"
               @replace="rs.reviewAction('replace', $event[0], $event[1])"
               @locate="rs.locate" />
</template>
