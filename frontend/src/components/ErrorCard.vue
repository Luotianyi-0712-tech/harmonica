<script setup>
import { computed } from 'vue'

const props = defineProps({
  error: { type: Object, default: null },
  title: { type: String, default: '出错了' },
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['retry', 'dismiss'])

const code = computed(() => props.error?.code || '')
const message = computed(() => props.error?.message || props.error || '请求失败')
const detail = computed(() => props.error?.detail || '')
const retryable = computed(() => Boolean(props.error?.retryable))
</script>

<template>
  <div class="error-card" role="alert" :class="{ compact }">
    <div class="error-main">
      <strong>{{ title }}</strong>
      <span class="error-message">{{ message }}</span>
      <code v-if="code" class="error-code">{{ code }}</code>
    </div>
    <details v-if="detail" class="error-detail">
      <summary>技术细节</summary>
      <pre>{{ detail }}</pre>
    </details>
    <div class="error-actions">
      <button v-if="retryable" class="ghost" type="button" @click="emit('retry')">重试</button>
      <button v-if="!compact" class="ghost" type="button" @click="emit('dismiss')">关闭</button>
    </div>
  </div>
</template>

<style scoped>
.error-card { border: 1px solid #fecaca; border-radius: 10px; background: #fff5f5; color: #991b1b; padding: 12px 14px; margin: 0 0 16px; display: grid; gap: 8px; }
.error-main { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; }
.error-message { font-size: 14px; }
.error-code { font-size: 11px; background: #fee2e2; border-radius: 4px; padding: 1px 6px; }
.error-detail { font-size: 12px; color: #7f1d1d; }
.error-detail pre { white-space: pre-wrap; word-break: break-word; margin-top: 4px; }
.error-actions { display: flex; gap: 8px; }
.compact { margin-bottom: 8px; }
</style>
