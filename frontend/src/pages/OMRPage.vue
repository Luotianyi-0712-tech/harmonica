<script setup>
import { onMounted, ref } from 'vue'
import { apiOmr, apiOmrEngines, apiOmrMidi, buildOmrForm, downloadBlob } from '../api.js'
import ErrorCard from '../components/ErrorCard.vue'
import { svgToPng } from '../sheet/layout.js'

const engines = ref([])
const engine = ref('')
const fileInput = ref(null)
const fileName = ref('')
const fileObj = ref(null)
const tempo = ref(90)
const chosenVoice = ref(-1)
const includeAcc = ref(false)

const loading = ref(false)
const error = ref(null)
const busy = ref('')
const result = ref(null)

onMounted(async () => {
  try {
    const body = await apiOmrEngines()
    engines.value = body.engines || []
  } catch (e) {
    /* engine list is non-fatal; recognition still works */
  }
})

function pickFile(e) {
  const f = e.target.files && e.target.files[0]
  fileObj.value = f || null
  fileName.value = f ? f.name : ''
}

async function run() {
  if (!fileObj.value) return
  loading.value = true
  error.value = null
  busy.value = ''
  result.value = null
  try {
    result.value = await apiOmr(buildOmrForm({
      file: fileObj.value,
      engine: engine.value,
      chosen_voice: chosenVoice.value,
      include_accompaniment: includeAcc.value,
      tempo: tempo.value,
    }))
  } catch (e) {
    error.value = { message: e.message, code: e.code || '' }
  } finally {
    loading.value = false
  }
}

function voiceOptions() {
  const n = result.value ? result.value.voice_count : 0
  const list = [{ value: -1, label: '默认（最高声部）' }]
  for (let i = 0; i < n; i++) list.push({ value: i, label: `声部 ${i + 1}` })
  return list
}

function downloadMusicXml() {
  if (!result.value) return
  const blob = new Blob([result.value.musicxml], { type: 'application/vnd.recordare.musicxml+xml' })
  downloadBlob(blob, 'score.musicxml')
  busy.value = '已下载 MusicXML'
}

function downloadJianpuSvg() {
  if (!result.value || !result.value.jianpu_svg) return
  const blob = new Blob([result.value.jianpu_svg], { type: 'image/svg+xml' })
  downloadBlob(blob, 'jianpu.svg')
  busy.value = '已下载简谱 SVG'
}

async function downloadJianpuPng() {
  if (!result.value || !result.value.jianpu_svg) return
  const blob = await svgToPng(result.value.jianpu_svg)
  downloadBlob(blob, 'jianpu.png')
  busy.value = '已下载简谱 PNG'
}

async function downloadMidi() {
  if (!result.value) return
  try {
    const blob = await apiOmrMidi(result.value.musicxml)
    downloadBlob(blob, 'score.mid')
    busy.value = '已下载 MIDI'
  } catch (e) {
    error.value = { message: e.message, code: e.code || '' }
  }
}
</script>

<template>
  <div class="card">
    <h2>图片 / PDF 五线谱 → 简谱</h2>
    <p style="color:var(--text-soft);font-size:13.5px;margin-top:0">
      上传五线谱照片或 PDF，识别为 MusicXML（五线谱源），再确定性生成数字简谱。识别引擎可选；若简谱生成失败会退化为钢琴谱（保留五线谱）。
    </p>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-bottom:14px">
      <label class="field">识别引擎
        <select v-model="engine">
          <option value="">自动（按可用性回退）</option>
          <option v-for="e in engines" :key="e.name" :value="e.name">
            {{ e.name }}{{ e.available ? '' : '（未安装）' }}
          </option>
        </select>
      </label>
      <input ref="fileInput" type="file" accept="image/*,.pdf" @change="pickFile">
      <button class="primary" :disabled="!fileObj" @click="run">识别并生成简谱</button>
      <span v-if="fileName" style="font-size:12.5px;color:var(--text-soft)">{{ fileName }}</span>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end">
      <label class="field" v-if="result">旋律声部
        <select v-model="chosenVoice">
          <option v-for="v in voiceOptions()" :key="v.value" :value="v.value">{{ v.label }}</option>
        </select>
      </label>
      <label class="field">速度
        <input type="number" v-model.number="tempo" min="20" max="240" step="1" style="width:90px">
      </label>
      <label class="check">
        <input type="checkbox" v-model="includeAcc"> 加入伴奏声部
      </label>
    </div>
  </div>

  <ErrorCard v-if="error" :message="error.message" :code="error.code" />

  <div v-if="loading" class="loading">识别中…（OMR 可能需要数十秒）</div>

  <div v-else-if="result" class="card">
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:10px">
      <h2 style="margin:0;flex:1">
        {{ result.key_label }} · {{ result.meter }}
        <span style="font-size:13px;color:var(--text-faint);font-weight:400">
          识别引擎：{{ result.engine }}
        </span>
      </h2>
      <button class="ghost" @click="downloadMusicXml">下载 MusicXML</button>
      <button class="ghost" v-if="result.jianpu_svg" @click="downloadJianpuSvg">下载简谱 SVG</button>
      <button class="ghost" v-if="result.jianpu_svg" @click="downloadJianpuPng">下载简谱 PNG</button>
      <button class="ghost" @click="downloadMidi">下载 MIDI</button>
    </div>

    <div v-if="!result.jianpu" style="padding:12px 14px;background:var(--surface-alt);
                border-radius:var(--radius);color:var(--warn);margin-bottom:12px">
      未能生成简谱，已退化为钢琴谱。可下载 MusicXML（五线谱）继续处理。
    </div>

    <div v-if="result.jianpu_svg" style="overflow-x:auto;border:1px solid var(--surface-alt);
                border-radius:var(--radius);padding:12px;background:#fff" v-html="result.jianpu_svg"></div>

    <div v-if="result.jianpu && result.jianpu.warnings.length" style="margin-top:10px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in result.jianpu.warnings" :key="i">校验：{{ w }}</div>
    </div>

    <details v-if="result.attempted && result.attempted.length" style="margin-top:12px;font-size:13px">
      <summary style="cursor:pointer;color:var(--text-soft)">识别过程（尝试的引擎 / 错误）</summary>
      <div style="margin-top:6px">尝试：{{ result.attempted.join(' → ') }}</div>
      <div v-for="(e, i) in result.omr_errors" :key="i" style="color:var(--text-faint)">{{ e }}</div>
    </details>

    <div v-if="result.warnings.length" style="margin-top:10px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in result.warnings" :key="i">警告：{{ w }}</div>
    </div>
  </div>

  <div v-else class="empty-state">上传一张五线谱图片或 PDF 开始识别</div>
</template>
