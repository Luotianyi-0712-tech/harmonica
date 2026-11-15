<script setup>
/** One prominent “paste box” for the image page.
 *
 * Replaces the old single-file drop card: the user can Ctrl+V a screenshot
 * (or several), drag multiple files in, or pick several files at once. Files
 * keep their add order and are emitted as one unit to the page, which runs
 * them through the serial OMR queue.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { asUploadFile } from '../composables/useBatchOmr.js'

const props = defineProps({
  busy: { type: Boolean, default: false },
  accept: { type: String, default: 'image/*,.pdf,application/pdf' },
  maxFiles: { type: Number, default: 30 },
})
const emit = defineEmits(['submit', 'clear', 'change'])

const files = ref([])
const notation = ref('auto')
const engine = ref('auto')
const page = ref(1)
const dragging = ref(false)
const focused = ref(false)
const notice = ref('')
const picker = ref(null)
const box = ref(null)

let sequence = 0
let dragDepth = 0
const seenEvents = new WeakSet()

const count = computed(() => files.value.length)
const canSubmit = computed(() => files.value.length > 0 && !props.busy)
const totalSize = computed(
  () => files.value.reduce((sum, entry) => sum + (entry.size || 0), 0),
)

const ACCEPT_EXT = /\.(png|jpe?g|webp|gif|bmp|tiff?|pdf|heic|avif)$/i

function isSupported(file) {
  if (!file) return false
  const type = String(file.type || '').toLowerCase()
  if (type.startsWith('image/')) return true
  if (type === 'application/pdf') return true
  return ACCEPT_EXT.test(String(file.name || ''))
}

function formatSize(bytes) {
  const value = Number(bytes) || 0
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
}

function makePreview(file) {
  if (typeof URL === 'undefined' || typeof URL.createObjectURL !== 'function') return ''
  if (!String(file.type || '').startsWith('image/')) return ''
  try { return URL.createObjectURL(file) } catch (_) { return '' }
}

function revoke(entry) {
  if (!entry?.preview) return
  try { URL.revokeObjectURL(entry.preview) } catch (_) { /* ignore */ }
}

function addFiles(input, source = '选择') {
  if (props.busy) return 0
  const incoming = Array.from(input || []).filter(Boolean)
  if (!incoming.length) {
    if (source === '粘贴') notice.value = '剪贴板里没有图片，请先截图再 Ctrl+V'
    return 0
  }
  let added = 0
  let skipped = 0
  incoming.forEach((raw) => {
    const file = asUploadFile(raw, `粘贴图片 ${files.value.length + 1}`)
    if (!isSupported(file)) { skipped += 1; return }
    if (props.maxFiles && files.value.length >= props.maxFiles) { skipped += 1; return }
    files.value.push({
      id: `img-${++sequence}`,
      file,
      name: file.name || `粘贴图片 ${files.value.length + 1}`,
      size: Number(file.size) || 0,
      kind: String(file.type || '').startsWith('image/') ? 'image' : 'pdf',
      preview: makePreview(file),
    })
    added += 1
  })
  if (added) {
    notice.value = `${source}加入 ${added} 张${skipped ? `，忽略 ${skipped} 个不支持的文件` : ''}`
    emit('change', files.value.map((entry) => entry.file))
  } else if (skipped) {
    notice.value = `已忽略 ${skipped} 个不支持的文件（仅支持图片 / PDF）`
  }
  return added
}

function clipboardFiles(data) {
  if (!data) return []
  const raw = []
  if (data.files && data.files.length) raw.push(...Array.from(data.files))
  if (data.items && data.items.length) {
    Array.from(data.items).forEach((item) => {
      if (!item || item.kind !== 'file' || typeof item.getAsFile !== 'function') return
      const file = item.getAsFile()
      if (file) raw.push(file)
    })
  }
  const seen = new Set()
  return raw.filter((file) => {
    const key = `${file.name || ''}|${file.size || 0}|${file.type || ''}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function onPaste(event) {
  if (props.busy) return
  if (seenEvents.has(event)) return
  seenEvents.add(event)
  const data = event.clipboardData
    || (typeof window !== 'undefined' ? window.clipboardData : null)
  const images = clipboardFiles(data).filter(isSupported)
  if (!images.length) {
    notice.value = '剪贴板里没有图片，请先截图再 Ctrl+V'
    return
  }
  if (typeof event.preventDefault === 'function') event.preventDefault()
  addFiles(images, '粘贴')
}

/** Paste is only hijacked when this box (or the page body) has focus, so the
 *  correction editor and other text fields keep their native paste. */
function onWindowPaste(event) {
  if (props.busy) return
  const active = typeof document !== 'undefined' ? document.activeElement : null
  if (!focused.value && active && active !== document.body) return
  onPaste(event)
}

function openPicker() {
  if (props.busy) return
  picker.value?.click()
}

function onPick(event) {
  addFiles(event.target?.files, '选择')
  if (event.target) event.target.value = ''
}

function onDragEnter() {
  dragDepth += 1
  if (!props.busy) dragging.value = true
}

function onDragLeave() {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragging.value = false
}

function onDrop(event) {
  if (typeof event.preventDefault === 'function') event.preventDefault()
  dragDepth = 0
  dragging.value = false
  if (props.busy) return
  const dropped = event.dataTransfer?.files
  if (!dropped || !dropped.length) {
    notice.value = '没有识别到拖入的文件'
    return
  }
  addFiles(dropped, '拖入')
}

function remove(index) {
  if (props.busy) return
  const [entry] = files.value.splice(index, 1)
  revoke(entry)
  notice.value = ''
  emit('change', files.value.map((item) => item.file))
}

function move(index, delta) {
  if (props.busy) return
  const target = index + delta
  if (target < 0 || target >= files.value.length) return
  const [entry] = files.value.splice(index, 1)
  files.value.splice(target, 0, entry)
  emit('change', files.value.map((item) => item.file))
}

function clear() {
  if (props.busy || !files.value.length) return
  files.value.forEach(revoke)
  files.value = []
  notice.value = ''
  emit('change', [])
  emit('clear')
}

function submit() {
  if (!canSubmit.value) return
  emit('submit', {
    files: files.value.map((entry) => entry.file),
    notation: notation.value,
    engine: engine.value,
    page: Number(page.value) || 1,
  })
}

onMounted(() => {
  if (typeof window !== 'undefined') window.addEventListener('paste', onWindowPaste)
})
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') window.removeEventListener('paste', onWindowPaste)
  files.value.forEach(revoke)
})

defineExpose({ files, addFiles, clear, openPicker })
</script>

<template>
  <section class="card multi-input" data-testid="multi-image-input" :class="{ busy }">
    <header class="mi-head">
      <div class="mi-heading">
        <span class="mi-kicker">图片输入 · 可多张</span>
        <h2>粘贴 / 拖入图片</h2>
        <p>五线谱或简谱照片、截图、扫描件、PDF 都可以；一次放多张，按下面的顺序逐张识别。</p>
      </div>
      <span class="mi-count" data-testid="multi-count">{{ count }} 张</span>
    </header>

    <div
      class="mi-editor"
      :class="{ dragging, 'is-busy': busy }"
      data-testid="multi-editor"
      @dragover.prevent
      @dragenter.prevent="onDragEnter"
      @dragleave.prevent="onDragLeave"
      @drop="onDrop"
    >
      <textarea
        ref="box"
        class="mi-box"
        rows="3"
        readonly
        spellcheck="false"
        data-testid="multi-paste-box"
        placeholder="Ctrl+V 粘贴截图、拖入多张图片，或点击选择"
        aria-label="粘贴或拖入图片的输入框"
        @paste="onPaste"
        @focus="focused = true"
        @blur="focused = false"
      ></textarea>
      <input
        ref="picker"
        class="visually-hidden"
        type="file"
        :accept="accept"
        multiple
        data-testid="multi-file-input"
        @change="onPick"
      />
      <div class="mi-editor-actions">
        <button class="primary" type="button" :disabled="busy" data-testid="multi-pick"
                @click="openPicker">选择图片（可多选）</button>
        <span class="mi-drop-hint">
          {{ dragging ? '松开鼠标即可加入' : '也可以把多张图片直接拖进这个框' }}
        </span>
        <span class="mi-key-hint" aria-hidden="true">Ctrl / ⌘ + V</span>
      </div>
    </div>

    <div v-if="count" class="mi-list" data-testid="multi-files">
      <div class="mi-list-head">
        <span>已添加 <b>{{ count }}</b> 张 · 共 {{ formatSize(totalSize) }} · 按列表顺序识别</span>
        <button class="ghost" type="button" :disabled="busy" data-testid="multi-clear"
                @click="clear">清空全部</button>
      </div>
      <ol class="mi-items">
        <li v-for="(entry, index) in files" :key="entry.id" class="mi-item"
            :data-name="entry.name" data-testid="multi-file">
          <span class="mi-order">{{ index + 1 }}</span>
          <span v-if="entry.preview" class="mi-thumb">
            <img :src="entry.preview" :alt="entry.name" />
          </span>
          <span v-else class="mi-thumb mi-thumb-pdf" aria-hidden="true">PDF</span>
          <div class="mi-item-copy">
            <strong :title="entry.name">{{ entry.name }}</strong>
            <span>{{ formatSize(entry.size) }} · {{ entry.kind === 'pdf' ? 'PDF' : '图片' }}</span>
          </div>
          <div class="mi-item-actions">
            <button class="ghost mi-icon" type="button" title="上移" aria-label="上移"
                    :disabled="busy || index === 0" @click="move(index, -1)">↑</button>
            <button class="ghost mi-icon" type="button" title="下移" aria-label="下移"
                    :disabled="busy || index === files.length - 1" @click="move(index, 1)">↓</button>
            <button class="ghost mi-icon danger" type="button" title="移除" aria-label="移除"
                    :disabled="busy" @click="remove(index)">×</button>
          </div>
        </li>
      </ol>
    </div>
    <p v-else class="mi-empty">
      还没有图片：点一下上面的输入框再 Ctrl+V 粘贴截图，或拖入 / 选择多张图片。
    </p>

    <div class="mi-settings">
      <label class="field">
        <span>记谱类型</span>
        <select v-model="notation" :disabled="busy">
          <option value="auto">自动判定</option>
          <option value="staff">五线谱</option>
          <option value="jianpu">简谱</option>
        </select>
      </label>
      <label class="field">
        <span>识别引擎</span>
        <select v-model="engine" :disabled="busy">
          <option value="auto">自动回退</option>
          <option value="homr">homr（五线谱照片）</option>
          <option value="jianpu">RapidOCR（简谱）</option>
          <option value="audiveris">Audiveris（PDF，需安装）</option>
        </select>
      </label>
      <label class="field">
        <span>PDF 页码</span>
        <input v-model.number="page" type="number" min="1" max="99" :disabled="busy" />
      </label>
      <span class="mi-settings-note">多张图片串行识别（不会同时占用内存），顺序 = 下面列表顺序。</span>
    </div>

    <p v-if="notice" class="mi-notice" data-testid="multi-notice">{{ notice }}</p>

    <footer class="mi-footer">
      <span class="mi-summary">
        {{ count > 1 ? `将按顺序识别 ${count} 张图片` : '添加图片后开始识别' }}
      </span>
      <button class="primary" type="button" data-testid="multi-submit" :disabled="!canSubmit"
              @click="submit">
        {{ busy ? '识别中…' : (count > 1 ? `识别 ${count} 张图片` : '识别并转换') }}
      </button>
    </footer>
  </section>
</template>

<style scoped>
.multi-input { display: grid; gap: 12px; }
.multi-input.busy { opacity: .92; }
.mi-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.mi-heading { display: grid; gap: 3px; }
.mi-kicker { font-size: 10px; letter-spacing: .12em; text-transform: uppercase; color: var(--accent-strong); font-weight: 700; }
.mi-heading h2 { font-size: 17px; color: #064e3b; margin: 0; }
.mi-heading p { font-size: 12.5px; color: var(--text-soft); line-height: 1.6; }
.mi-count { flex: none; font-size: 11px; color: var(--accent-strong); background: var(--accent-pale); border: 1px solid var(--accent-border); border-radius: 999px; padding: 3px 10px; }

.mi-editor { border: 1.5px solid var(--border); border-radius: 12px; background: #fff; transition: border-color .15s, box-shadow .15s, background .15s; }
.mi-editor:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(16, 185, 129, .12); }
.mi-editor.dragging { border-color: var(--accent-strong); background: var(--accent-pale); border-style: dashed; }
.mi-editor.is-busy { background: #fbfdfc; }
textarea.mi-box {
  display: block; width: 100%; min-height: 92px; border: none; border-radius: 12px 12px 0 0;
  background: transparent; padding: 16px 18px 4px; resize: vertical;
  font-size: 14.5px; line-height: 1.6; color: var(--text); cursor: text;
}
textarea.mi-box:focus { box-shadow: none; }
textarea.mi-box::placeholder { color: var(--text-faint); font-size: 14px; }
.mi-editor-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 12px 12px; }
.mi-drop-hint { font-size: 11.5px; color: var(--text-faint); }
.mi-key-hint { margin-left: auto; font-size: 10.5px; color: var(--text-faint); border: 1px solid var(--border); border-radius: 6px; padding: 2px 7px; background: #f8faf9; }
.visually-hidden { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }

.mi-list { display: grid; gap: 8px; }
.mi-list-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 11.5px; color: var(--text-soft); }
.mi-list-head b { color: var(--accent-strong); }
.mi-list-head .ghost { padding: 3px 10px; font-size: 11px; }
.mi-items { list-style: none; display: grid; gap: 6px; margin: 0; padding: 0; }
.mi-item { display: flex; align-items: center; gap: 10px; border: 1px solid var(--border); border-radius: 10px; padding: 6px 9px; background: #fcfefd; }
.mi-order { flex: none; width: 22px; height: 22px; border-radius: 7px; display: grid; place-items: center; font-size: 11px; font-weight: 700; color: var(--accent-strong); background: var(--accent-pale); border: 1px solid var(--accent-border); }
.mi-thumb { flex: none; width: 42px; height: 42px; border-radius: 8px; overflow: hidden; border: 1px solid var(--border); background: #fff; display: grid; place-items: center; }
.mi-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.mi-thumb-pdf { font-size: 10px; font-weight: 700; color: #b45309; background: var(--warn-pale); border-color: #fde68a; }
.mi-item-copy { display: grid; gap: 1px; min-width: 0; flex: 1; }
.mi-item-copy strong { font-size: 12.5px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mi-item-copy span { font-size: 10.5px; color: var(--text-faint); }
.mi-item-actions { display: flex; align-items: center; gap: 4px; flex: none; }
.mi-icon { width: 26px; height: 26px; padding: 0; font-size: 13px; line-height: 1; }
.mi-icon.danger:hover { border-color: #fecaca; color: var(--danger); background: var(--danger-pale); }
.mi-empty { font-size: 12px; color: var(--text-faint); }
.mi-settings { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.mi-settings-note { font-size: 10.5px; color: var(--text-faint); padding-bottom: 7px; }
.mi-notice { font-size: 11.5px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 8px; padding: 6px 9px; }
.mi-footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding-top: 2px; }
.mi-summary { font-size: 11.5px; color: var(--text-faint); }
@media (max-width: 700px) {
  .mi-head { flex-direction: column; }
  .mi-key-hint { display: none; }
  .mi-settings .field { min-width: 100px; }
  .mi-settings-note { padding-bottom: 0; }
  .mi-footer .primary { width: 100%; }
}
</style>
