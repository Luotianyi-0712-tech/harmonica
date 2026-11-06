<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Skeleton from './Skeleton.vue'
import EmptyState from './EmptyState.vue'
import { api as defaultApi } from '../api.js'

const props = defineProps({
  api: { type: Object, default: null },
  limit: { type: Number, default: 8 },
})
const emit = defineEmits(['convert', 'open-external', 'downloaded'])

const client = props.api || defaultApi
const q = ref('')
const tier = ref('all')
const loading = ref(false)
const error = ref(null)
const items = ref([])
const mock = ref(false)
let seq = 0
let debounceTimer = null
let controller = null

const hasItems = computed(() => items.value.length > 0)

async function search() {
  const id = ++seq
  if (controller) controller.abort()
  controller = new AbortController()
  loading.value = true
  error.value = null
  try {
    const payload = await client.searchLibrary({
      q: q.value.trim(), tier: tier.value, page: 1, page_size: props.limit,
    }, controller.signal)
    if (id !== seq) return
    const primary = payload?.results || payload?.items || []
    const external = payload?.external_results || []
    items.value = [...primary, ...external].map((item) => ({
      ...item,
      source: item.source || item.provider || 'library',
      license: item.license || item.license_note || '见原站许可',
      file_url: item.file_url || item.download_url || null,
      page_url: item.page_url || item.source_url || null,
    }))
    mock.value = Boolean(payload?.mock)
  } catch (err) {
    if (id !== seq) return
    if (err?.name === 'AbortError') return
    error.value = { message: err?.message || '搜索失败', code: err?.code || 'ERR_LIBRARY' }
    items.value = []
  } finally {
    if (id === seq) loading.value = false
  }
}

function onInput() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(search, 300)
}

function setTier(next) {
  tier.value = next
  search()
}

function openExternal(item) {
  const url = item.file_url || item.page_url || item.search_url
  if (!url) return
  if (typeof window !== 'undefined') window.open(url, '_blank', 'noopener,noreferrer')
  emit('open-external', item)
}

function convert(item) {
  if (item.tier === 'B') {
    openExternal(item)
    return
  }
  emit('convert', item)
}

onMounted(search)
onBeforeUnmount(() => {
  if (debounceTimer) clearTimeout(debounceTimer)
  if (controller) controller.abort()
})

watch(() => props.limit, search)
</script>

<template>
  <section class="card library" data-testid="library-search">
    <header class="library-head">
      <div>
        <h2>免费曲库</h2>
        <p>公版 / CC 曲目可站内直接转换；B 级只给原站入口，下载后拖回本站。</p>
      </div>
      <span v-if="mock" class="mock-chip">演示曲库</span>
    </header>

    <div class="library-searchrow">
      <label class="search-box">
        <span aria-hidden="true">⌕</span>
        <input v-model="q" type="search" placeholder="搜标题 / 作曲家 / 风格 / 来源"
               aria-label="搜索曲库" @input="onInput" @keydown.enter.prevent="search" />
      </label>
      <div class="tier-tabs" role="tablist" aria-label="曲库等级">
        <button v-for="tab in [['all', '全部'], ['A', 'A 站内'], ['B', 'B 外链']]" :key="tab[0]"
                type="button" role="tab" :aria-selected="tier === tab[0]"
                :class="{ active: tier === tab[0] }" @click="setTier(tab[0])">{{ tab[1] }}</button>
      </div>
    </div>

    <Skeleton v-if="loading && !hasItems" :lines="4" title="正在搜索曲库…" />
    <p v-else-if="error" class="library-error">{{ error.message }}</p>
    <EmptyState v-else-if="!hasItems" title="没有匹配的曲目"
                hint="换个关键词，或直接上传本地 MIDI / MusicXML。" />
    <ul v-else class="library-list">
      <li v-for="item in items" :key="item.id" class="library-item">
        <div class="item-main">
          <div class="item-title">
            <strong>{{ item.title }}</strong>
            <span class="tier" :data-tier="item.tier">{{ item.tier }}</span>
          </div>
          <p>{{ item.composer || '未知作曲家' }} · {{ item.genre || '—' }} · {{ item.key || '—' }} · {{ item.meter || '—' }}</p>
          <small>{{ item.source }} · {{ item.license }}</small>
        </div>
        <div class="item-actions">
          <button v-if="item.tier === 'A' && item.convertible !== false" class="primary" type="button" @click="convert(item)">转换</button>
          <span v-else-if="item.tier === 'A'" class="drag-hint">暂无 MIDI</span>
          <template v-else>
            <button v-if="item.file_url" class="ghost" type="button" @click="openExternal(item)">直接下载</button>
            <button v-else class="ghost" type="button" @click="openExternal(item)">去原站</button>
            <span class="drag-hint">下载后拖进来</span>
          </template>
        </div>
      </li>
    </ul>
    <p v-if="hasItems" class="library-foot">A 级：站内转换；B 级：仅外链，不在服务端抓取。许可与来源随详情展示。</p>
  </section>
</template>

<style scoped>
.library { padding: 16px 18px; }
.library-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 10px; }
.library-head h2 { font-size: 15px; margin: 0; color: #064e3b; }
.library-head p { font-size: 11.5px; color: var(--text-faint); margin-top: 2px; }
.mock-chip { font-size: 10px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
.library-searchrow { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
.search-box { display: flex; align-items: center; gap: 7px; flex: 1; min-width: 200px; border: 1px solid var(--border); border-radius: 8px; padding: 0 10px; background: #fff; color: var(--text-faint); }
.search-box input { flex: 1; border: none; padding: 8px 0; font-size: 13px; background: none; outline: none; }
.tier-tabs { display: flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: #fff; }
.tier-tabs button { border: none; background: none; padding: 7px 10px; font-family: inherit; font-size: 11.5px; color: var(--text-soft); cursor: pointer; }
.tier-tabs button.active { background: var(--accent-pale); color: var(--accent-strong); font-weight: 700; }
.library-list { list-style: none; display: grid; gap: 6px; }
.library-item { display: flex; justify-content: space-between; gap: 12px; align-items: center; padding: 8px 10px; border: 1px solid #eef2f1; border-radius: 9px; background: #fff; }
.library-item:hover { border-color: var(--accent-border); background: #fcfefd; }
.item-main { min-width: 0; display: grid; gap: 1px; }
.item-title { display: flex; align-items: center; gap: 6px; }
.item-title strong { font-size: 13px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tier { font-size: 9px; border-radius: 3px; padding: 0 4px; background: var(--accent-pale); color: var(--accent-strong); border: 1px solid var(--accent-border); }
.tier[data-tier="B"] { background: #f8fafc; color: #64748b; border-color: #e2e8f0; }
.item-main p, .item-main small { font-size: 10.5px; color: var(--text-faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.item-actions { display: flex; align-items: center; gap: 6px; flex: none; flex-wrap: wrap; justify-content: flex-end; }
.item-actions .primary, .item-actions .ghost { padding: 5px 10px; font-size: 11.5px; }
.drag-hint { font-size: 10px; color: var(--text-faint); }
.library-error { font-size: 12px; color: var(--danger); }
.library-foot { font-size: 10.5px; color: var(--text-faint); margin-top: 8px; }
@media (max-width: 700px) {
  .library { padding: 14px; }
  .library-item { flex-direction: column; align-items: stretch; }
  .item-actions { justify-content: flex-start; }
}
</style>
