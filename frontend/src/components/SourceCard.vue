<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  title: { type: String, default: '选择输入' },
  subtitle: { type: String, default: '' },
  accept: { type: String, default: '' },
  acceptLabel: { type: String, default: '' },
  multiple: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  submitLabel: { type: String, default: '开始转换' },
  submitDisabled: { type: Boolean, default: false },
  mode: { type: String, default: 'file' },
  text: { type: String, default: '' },
  placeholder: { type: String, default: '在这里粘贴内容…' },
  rows: { type: Number, default: 6 },
  hint: { type: String, default: '' },
  fileName: { type: String, default: '' },
})
const emit = defineEmits(['file', 'submit', 'update:text', 'clear'])
const dragging = ref(false)
const input = ref(null)
let dragDepth = 0

const label = computed(() => props.acceptLabel || props.accept || '任意支持的乐谱文件')
const chosen = computed(() => props.fileName || '')

function pick() {
  if (props.busy) return
  input.value?.click()
}

function onPick(event) {
  const file = event.target.files && event.target.files[0]
  if (file) emit('file', file)
  event.target.value = ''
}

function onDrop(event) {
  event.preventDefault()
  dragDepth = 0
  dragging.value = false
  if (props.busy) return
  const file = event.dataTransfer?.files?.[0]
  if (file) emit('file', file)
}

function onDragEnter() {
  dragDepth += 1
  if (!props.busy) dragging.value = true
}

function onDragLeave() {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragging.value = false
}
</script>

<template>
  <section class="card source-card">
    <header class="source-head">
      <div>
        <h2>{{ title }}</h2>
        <p v-if="subtitle" class="source-sub">{{ subtitle }}</p>
      </div>
      <slot name="badge" />
    </header>

    <div v-if="mode === 'file'" class="source-body">
      <div
        class="dropzone"
        :class="{ dragging, busy }"
        role="button"
        tabindex="0"
        data-testid="source-drop"
        @click="pick"
        @keydown.enter.prevent="pick"
        @keydown.space.prevent="pick"
        @dragover.prevent
        @dragenter.prevent="onDragEnter"
        @dragleave.prevent="onDragLeave"
        @drop="onDrop"
      >
        <input ref="input" class="visually-hidden" type="file" :accept="accept || undefined"
               :multiple="multiple" @change="onPick" />
        <div class="drop-icon" aria-hidden="true">
          <svg viewBox="0 0 32 32" width="34" height="34" fill="none">
            <path d="M16 21V7m0 0-5 5m5-5 5 5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M6 21v3a3 3 0 0 0 3 3h14a3 3 0 0 0 3-3v-3" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
        </div>
        <div class="drop-copy">
          <strong>{{ chosen ? chosen : '拖入文件，或点击选择' }}</strong>
          <span>{{ chosen ? '已选择文件 · 点击可重新选择' : label }}</span>
        </div>
        <span v-if="busy" class="busy-dot" aria-label="处理中"></span>
      </div>
      <div v-if="$slots.extra" class="source-extra"><slot name="extra" /></div>
    </div>

    <div v-else class="source-body source-body-text">
      <textarea
        :value="text"
        :rows="rows"
        :placeholder="placeholder"
        spellcheck="false"
        data-testid="source-text"
        @input="emit('update:text', $event.target.value)"
      ></textarea>
      <div v-if="$slots.extra" class="source-extra"><slot name="extra" /></div>
    </div>

    <p v-if="hint" class="source-hint">{{ hint }}</p>

    <footer class="source-actions">
      <div class="source-actions-left">
        <slot name="actions" />
      </div>
      <div class="source-actions-right">
        <button v-if="chosen || mode === 'text'" class="ghost" type="button" :disabled="busy"
                @click="emit('clear')">清空</button>
        <button class="primary" type="button" data-testid="source-submit"
                :disabled="busy || submitDisabled" @click="emit('submit')">
          {{ busy ? '处理中…' : submitLabel }}
        </button>
      </div>
    </footer>
    <slot name="footer" />
  </section>
</template>

<style scoped>
.source-card { padding: 18px 20px; }
.source-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
.source-head h2 { font-size: 16px; color: #064e3b; margin: 0; }
.source-sub { font-size: 12.5px; color: var(--text-soft); margin-top: 2px; line-height: 1.6; }
.source-body { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 14px; align-items: end; }
.source-body-text { grid-template-columns: minmax(0, 1fr); }
.dropzone { position: relative; display: flex; align-items: center; gap: 14px; min-height: 104px; padding: 16px 18px; border: 1.5px dashed var(--accent-border); border-radius: 12px; background: linear-gradient(180deg, #f8fdfb, #f1faf6); cursor: pointer; transition: border-color .15s, background .15s, transform .15s; }
.dropzone:hover, .dropzone:focus-visible { border-color: var(--accent); background: #ecfdf5; outline: none; }
.dropzone.dragging { border-color: var(--accent-strong); background: #d1fae5; transform: translateY(-1px); }
.dropzone.busy { cursor: progress; opacity: .8; }
.drop-icon { width: 46px; height: 46px; border-radius: 12px; display: grid; place-items: center; background: #fff; border: 1px solid var(--accent-border); color: var(--accent-strong); flex: none; }
.drop-copy { display: grid; gap: 2px; min-width: 0; }
.drop-copy strong { font-size: 14px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 46ch; }
.drop-copy span { font-size: 12px; color: var(--text-faint); }
.busy-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); animation: pulse 1s infinite; margin-left: auto; }
@keyframes pulse { 50% { opacity: .25; } }
.source-extra { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
textarea { width: 100%; min-height: 128px; resize: vertical; font-family: ui-monospace, "Cascadia Code", Consolas, monospace; font-size: 13px; line-height: 1.7; background: #fbfdfc; }
.source-hint { font-size: 12px; color: var(--text-faint); margin-top: 8px; }
.source-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
.source-actions-left, .source-actions-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.visually-hidden { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
@media (max-width: 700px) {
  .source-card { padding: 15px; }
  .source-body { grid-template-columns: minmax(0, 1fr); }
  .dropzone { min-height: 88px; }
  .source-actions-right { width: 100%; justify-content: flex-end; }
}
</style>
