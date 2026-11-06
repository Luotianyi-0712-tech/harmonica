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
const notation = ref('auto')
const engine = ref('auto')
const page = ref(1)

function onFile(next) {
  file.value = next
  fileName.value = next?.name || ''
}

function submit() {
  if (!file.value) return
  const form = new FormData()
  form.append('file', file.value, file.value.name || 'score')
  form.append('notation', notation.value)
  form.append('engine', engine.value)
  form.append('page', String(page.value || 1))
  form.append('source_instrument', 'auto')
  form.append('options', JSON.stringify(normalizeOptions(props.options || {})))
  emit('submit', form)
}

function clear() {
  file.value = null
  fileName.value = ''
  emit('clear')
}
</script>

<template>
  <SourceCard
    title="上传图片 / PDF"
    subtitle="五线谱或简谱照片、扫描件、PDF 均可；识别是异步作业，阶段与进度会实时显示。"
    accept="image/*,.pdf,application/pdf"
    accept-label="PNG / JPG / WEBP / PDF · 单页或选页"
    :file-name="fileName"
    :busy="busy"
    submit-label="识别并转换"
    :submit-disabled="!file"
    @file="onFile"
    @submit="submit"
    @clear="clear"
  >
    <template #extra>
      <label class="field">
        <span>记谱类型</span>
        <select v-model="notation">
          <option value="auto">自动判定</option>
          <option value="staff">五线谱</option>
          <option value="jianpu">简谱</option>
        </select>
      </label>
      <label class="field">
        <span>识别引擎</span>
        <select v-model="engine">
          <option value="auto">自动回退</option>
          <option value="homr">homr（五线谱照片）</option>
          <option value="jianpu">RapidOCR（简谱）</option>
          <option value="audiveris">Audiveris（PDF，需安装）</option>
        </select>
      </label>
      <label class="field">
        <span>PDF 页码</span>
        <input v-model.number="page" type="number" min="1" max="99" />
      </label>
    </template>
    <template #actions>
      <span class="panel-note">识别结果会先给可编辑的 MusicXML / 简谱文本，再转口琴谱。</span>
    </template>
  </SourceCard>
</template>

<style scoped>
.panel-note { font-size: 10.5px; color: var(--text-faint); }
</style>
