<script setup>
import { computed, ref } from 'vue'
import { displayTab, noteName, reviewLabel } from '../review/store.js'

const props = defineProps({
  items: { type: Array, default: () => [] },
  pending: { type: Number, default: 0 },
  confirmed: { type: Boolean, default: true },
})
const emit = defineEmits(['accept', 'reject', 'replace', 'locate', 'accept-all'])

const hasReviewable = computed(() => props.items.some((it) => it.kind === 'sub' || it.kind === 'substitution'))
const showAll = ref(false)
const autoItems = computed(() => props.items.filter((it) => it.status === 'accepted'))
const visibleItems = computed(() => {
  if (showAll.value) return props.items
  const actionable = props.items.filter((it) => it.status !== 'accepted')
  return [...actionable, ...autoItems.value.slice(0, 8)]
})
const hiddenCount = computed(() => Math.max(0, props.items.length - visibleItems.value.length))

function candidateValue(item) {
  return item.replacement ?? item.replaced_midi ?? item.original_midi
}

function onReplace(item, event) {
  emit('replace', item.id, Number(event.target.value))
}
</script>

<template>
  <section class="card review-panel" data-testid="review-panel">
    <header class="review-head">
      <div>
        <h2>复核 <span class="count">{{ items.length }}</span></h2>
        <p class="review-note">
          <template v-if="pending">{{ pending }} 条待确认，确认后才能导出（门禁）</template>
          <template v-else-if="!confirmed">有未解决项，请处理后再导出</template>
          <template v-else>已全部确认，可导出</template>
        </p>
      </div>
      <button v-if="pending" class="ghost" type="button" @click="emit('accept-all')">全部接受</button>
    </header>

    <p v-if="!items.length" class="review-empty">本结果没有弯音/改音/八度移位等待确认项。</p>

    <ul v-else class="review-list">
      <li v-for="item in visibleItems" :key="item.id" class="review-item" :data-status="item.status">
        <div class="review-kind">
          <span class="kind-badge" :data-kind="item.kind">{{ reviewLabel(item.kind) }}</span>
          <span class="measure" role="button" tabindex="0" @click="emit('locate', item.measure)"
                @keydown.enter.prevent="emit('locate', item.measure)">第 {{ item.measure }} 小节</span>
        </div>
        <div class="review-body">
          <template v-if="hasReviewable && item.kind.includes('sub')">
            <span>{{ noteName(item.original_midi) }} → {{ noteName(item.replaced_midi) }}</span>
            <select v-if="item.candidates?.length" :value="candidateValue(item)"
                    :disabled="item.status !== 'pending'" @change="onReplace(item, $event)">
              <option v-for="c in item.candidates" :key="c" :value="c">{{ noteName(c) }}</option>
            </select>
          </template>
          <template v-else-if="item.kind === 'bend'">
            <span>{{ noteName(item.note_midi) }} → {{ displayTab(item.tab) }}</span>
          </template>
          <template v-else>
            <span>{{ item.detail || item.reason || item.tab || '自动处理' }}</span>
          </template>
          <span v-if="item.reason" class="reason">{{ item.reason }}</span>
        </div>
        <div class="review-actions">
          <template v-if="item.status === 'pending'">
            <button class="ghost" type="button" @click="emit('accept', item.id)">接受</button>
            <button class="ghost danger" type="button" @click="emit('reject', item.id)">拒绝</button>
          </template>
          <span v-else-if="item.status === 'accepted'" class="status ok">已接受</span>
          <span v-else class="status no">未解决</span>
        </div>
      </li>
    </ul>
    <div v-if="hiddenCount" class="review-more">
      <span>另有 {{ hiddenCount }} 条自动处理项</span>
      <button class="ghost" type="button" @click="showAll = true">展开全部（{{ items.length }}）</button>
    </div>
    <div v-else-if="showAll && items.length > 8" class="review-more">
      <button class="ghost" type="button" @click="showAll = false">收起自动处理项</button>
    </div>
  </section>
</template>

<style scoped>
.review-panel { padding: 14px 16px; }
.review-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 8px; }
.review-head h2 { font-size: 14px; margin: 0; color: #064e3b; }
.count { font-size: 11px; color: var(--text-faint); background: var(--surface-alt); border-radius: 999px; padding: 1px 7px; margin-left: 4px; }
.review-note { font-size: 11.5px; color: var(--text-faint); margin-top: 2px; }
.review-list { list-style: none; display: grid; gap: 6px; }
.review-item { display: grid; grid-template-columns: 160px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: #fff; }
.review-item[data-status="pending"] { border-color: #fde68a; background: #fffcf5; }
.review-item[data-status="rejected"] { background: var(--danger-pale); border-color: #fecaca; }
.review-kind { display: flex; align-items: center; gap: 8px; }
.kind-badge { font-size: 10.5px; border-radius: 4px; padding: 1px 6px; background: var(--accent-pale); color: var(--accent-strong); }
.kind-badge[data-kind="bend"] { background: var(--warn-pale); color: #b45309; }
.measure { font-size: 11.5px; color: var(--text-faint); cursor: pointer; }
.review-body { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12.5px; color: var(--text-soft); }
.review-body select { padding: 3px 6px; font-size: 12px; }
.reason { font-size: 11px; color: var(--text-faint); }
.review-actions { display: flex; gap: 6px; align-items: center; }
.status { font-size: 11.5px; }
.status.ok { color: var(--accent-strong); }
.status.no { color: var(--danger); }
.danger:hover { border-color: var(--danger); color: var(--danger); }
.review-empty { font-size: 12px; color: var(--text-faint); }
.review-more { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 8px; font-size: 11px; color: var(--text-faint); }
.review-more button { padding: 4px 10px; font-size: 11px; }
@media (max-width: 700px) {
  .review-item { grid-template-columns: minmax(0, 1fr) auto; }
  .review-kind { grid-column: 1 / -1; }
  .review-body { grid-column: 1 / -1; }
}
</style>
