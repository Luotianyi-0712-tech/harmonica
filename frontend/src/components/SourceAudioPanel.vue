<script setup>
import { ref } from 'vue'
import SourceCard from './SourceCard.vue'
import { normalizeOptions } from '../api.js'

const props = defineProps({
  busy: { type: Boolean, default: false },
  options: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['submit', 'clear'])

const file = ref(null)
const fileName = ref('')
const mode = ref('mono')
const bpm = ref('')
const grid = ref('1/16')
const recording = ref(false)
const recordError = ref('')
let recorder = null
let chunks = []
let stream = null

function onFile(next) {
  file.value = next
  fileName.value = next?.name || ''
}

function submit() {
  if (!file.value) return
  const form = new FormData()
  form.append('file', file.value, file.value.name || 'audio')
  form.append('mode', mode.value)
  form.append('grid', grid.value)
  form.append('options', JSON.stringify(normalizeOptions(props.options || {})))
  if (bpm.value !== '' && Number(bpm.value) > 0) form.append('bpm', String(Number(bpm.value)))
  form.append('source_instrument', 'auto')
  emit('submit', form)
}

function clear() {
  file.value = null
  fileName.value = ''
  emit('clear')
}

async function toggleRecord() {
  recordError.value = ''
  if (recording.value) {
    recorder?.stop()
    recording.value = false
    stream?.getTracks().forEach((t) => t.stop())
    stream = null
    return
  }
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('浏览器不支持录音')
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    chunks = []
    recorder = new MediaRecorder(stream)
    recorder.ondataavailable = (event) => { if (event.data?.size) chunks.push(event.data) }
    recorder.onstop = () => {
      const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' })
      const picked = new File([blob], `recording-${Date.now()}.webm`, { type: blob.type })
      onFile(picked)
    }
    recorder.start()
    recording.value = true
  } catch (err) {
    recordError.value = err?.message || '无法启动录音'
    recording.value = false
  }
}

function onRecordFile(event) {
  const picked = event.target.files?.[0]
  if (picked) onFile(picked)
  event.target.value = ''
}
</script>

<template>
  <SourceCard
    title="上传音频 / 直接录音"
    subtitle="L1 只保留一段单声部主旋律（8–60 秒）：哼唱、口哨、单乐器、独奏。"
    accept="audio/*,.mp3,.wav,.flac,.m4a,.ogg"
    accept-label="MP3 / WAV / FLAC / M4A · ≤10MB · 8–60 秒"
    :file-name="fileName"
    :busy="busy"
    submit-label="转写并生成口琴谱"
    :submit-disabled="!file"
    @file="onFile"
    @submit="submit"
    @clear="clear"
  >
    <template #extra>
      <label class="field">
        <span>模式</span>
        <select v-model="mode">
          <option value="mono">单声部主旋律</option>
          <option value="polyphonic">复音（仅提主旋律）</option>
        </select>
      </label>
      <label class="field">
        <span>BPM（可留空自动）</span>
        <input v-model="bpm" type="number" min="40" max="220" placeholder="自动" />
      </label>
      <label class="field">
        <span>量化网格</span>
        <select v-model="grid">
          <option value="1/4">1/4</option>
          <option value="1/8">1/8</option>
          <option value="1/16">1/16</option>
          <option value="triplet">三连音</option>
        </select>
      </label>
    </template>
    <template #actions>
      <button class="ghost" type="button" :disabled="props.busy" @click="toggleRecord">
        {{ recording ? '停止录音' : '● 直接录音' }}
      </button>
      <label class="ghost file-record">
        选录音文件
        <input type="file" accept="audio/*" class="visually-hidden" @change="onRecordFile" />
      </label>
      <span v-if="recordError" class="record-error">{{ recordError }}</span>
    </template>
    <template #footer>
      <p class="audio-hint">首次播放/录音需要一次用户点击解锁浏览器音频；复音输入会标低置信，不承诺自动分轨。</p>
    </template>
  </SourceCard>
</template>

<style scoped>
.audio-hint { font-size: 10.5px; color: var(--text-faint); margin-top: 6px; }
.record-error { font-size: 10.5px; color: var(--danger); }
.file-record { position: relative; overflow: hidden; display: inline-flex; align-items: center; }
.visually-hidden { position: absolute; width: 1px; height: 1px; opacity: 0; }
</style>
