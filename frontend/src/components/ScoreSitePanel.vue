<script setup>
/** Online score-site search panel (简谱之家 / 爱曲谱网).
 *
 * Self-contained: it talks to ``/api/score-sites/*`` directly by default, or
 * accepts an ``api`` prop with ``{providers, search, detail, image}`` for tests
 * and for the parent page. Integration contract for ImagePage:
 *
 *   <ScoreSitePanel :busy="busy" @pick-image="onPickImage" @error="..." />
 *
 * ``pick-image`` payload:
 *   {
 *     file: File,                     // GIF/PNG fetched through the image proxy
 *     meta: {
 *       title, detail_url, source,
 *       kind,        // OMR notation: 简谱 -> 'jianpu', 吉他谱 -> 'tab'
 *       site_kind,   // raw origin kind: 'jianpu' | 'jitapu'
 *       notation,    // same as kind (explicit alias for the parent)
 *       image_url, page, pages, license_note
 *     }
 *   }
 *
 * The parent can feed ``file`` into its existing OMR FormData flow. If OMR does
 * not support ``tab`` yet, the parent should fall back to opening ``detail_url``;
 * this panel always keeps a visible "去原站" link for that reason.
 */
import { computed, onMounted, reactive, ref, watch } from 'vue'

const props = defineProps({
  api: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  source: { type: String, default: 'jianpujia' },
  kind: { type: String, default: 'jianpu' },
  limit: { type: Number, default: 12 },
})
const emit = defineEmits(['pick-image', 'error'])

const FALLBACK_KINDS = [
  { id: 'jianpu', label: '简谱' },
  { id: 'jitapu', label: '吉他谱' },
]
const FALLBACK_LICENSE = '仅限个人学习/研究使用；版权归原站与作者所有，本站不存储文件、不提供商业分发。'

/* ------------------------------------------------------------------ HTTP */
async function readPayload(res) {
  const text = await res.text().catch(() => '')
  let payload = {}
  if (text) {
    try { payload = JSON.parse(text) } catch (_) { payload = { message: text.slice(0, 200) } }
  }
  if (!res.ok) {
    const err = new Error(payload.message || `请求失败（HTTP ${res.status}）`)
    err.code = payload.code || 'ERR_SCORE_SITE'
    err.detail = payload.detail || ''
    err.status = res.status
    throw err
  }
  return payload
}

function buildQuery(params) {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value != null && value !== '') qs.set(key, String(value))
  })
  return qs.toString()
}

const defaultClient = {
  async providers() {
    return readPayload(await fetch('/api/score-sites/providers'))
  },
  async search({ q, source, kind, limit }) {
    return readPayload(await fetch(`/api/score-sites/search?${buildQuery({ q, source, kind, limit })}`))
  },
  async detail(url, { source } = {}) {
    return readPayload(await fetch(`/api/score-sites/detail?${buildQuery({ url, source })}`))
  },
  async image(url, { source } = {}) {
    const res = await fetch(`/api/score-sites/image?${buildQuery({ url, source })}`)
    if (!res.ok) {
      const err = new Error('图片下载失败，请点「去原站」查看')
      try {
        const payload = await readPayload(res)
        err.message = payload.message || err.message
        err.code = payload.code || 'ERR_SCORE_SITE'
        err.detail = payload.detail || ''
      } catch (_) { /* keep the friendly fallback */ }
      throw err
    }
    const blob = await res.blob()
    return { blob, contentType: res.headers.get('content-type') || blob.type || 'image/gif' }
  },
}

const client = props.api || defaultClient

/* ----------------------------------------------------------------- state */
const providers = ref([])
const source = ref(props.source)
const kind = ref(props.kind)
const query = ref('')
const loading = ref(false)
const error = ref('')
const providerWarning = ref('')
const items = ref([])
const warnings = ref([])
const licenseNote = ref(FALLBACK_LICENSE)
const storeNote = ref('本站只做临时转交，不落盘、不建库。')
const picking = ref('')
const pageChoice = reactive({})

const sourceOptions = computed(() => {
  if (providers.value.length) return providers.value
  return [{ id: 'jianpujia', label: '简谱之家', homepage: 'https://www.jianpujia.com/' }]
})
const selectedProvider = computed(
  () => sourceOptions.value.find((p) => p.id === source.value) || sourceOptions.value[0])
const kindOptions = computed(() => {
  const fromProvider = selectedProvider.value?.kinds
  return fromProvider && fromProvider.length ? fromProvider : FALLBACK_KINDS
})
const busy = computed(() => props.busy || loading.value)
const canSearch = computed(() => Boolean(query.value.trim()) && !busy.value)

onMounted(async () => {
  try {
    const payload = await client.providers()
    providers.value = payload?.providers || []
    if (payload?.license_note) licenseNote.value = payload.license_note
    if (payload?.store_note) storeNote.value = payload.store_note
    const ids = providers.value.map((p) => p.id)
    if (ids.length && !ids.includes(source.value)) source.value = ids[0]
    const kinds = kindOptions.value.map((k) => k.id)
    if (kinds.length && !kinds.includes(kind.value)) kind.value = kinds[0]
  } catch (err) {
    providerWarning.value = err?.message || '谱站列表加载失败，已使用内置默认配置'
  }
})

// Switching providers changes the valid `kind` set (2qupu adds 全部曲谱).
// Never leave a stale `qupu` selected when going back to jianpujia, or the
// search API answers ERR_SCORE_SITE_KIND.
watch(source, () => {
  const kinds = kindOptions.value.map((k) => k.id)
  if (kinds.length && !kinds.includes(kind.value)) kind.value = kinds[0]
})

/* --------------------------------------------------------------- actions */
async function search() {
  const text = query.value.trim()
  if (!text || busy.value) return
  loading.value = true
  error.value = ''
  items.value = []
  warnings.value = []
  try {
    const payload = await client.search({
      q: text, source: source.value, kind: kind.value, limit: props.limit,
    })
    items.value = (payload?.items || []).map((item) => ({ ...item }))
    warnings.value = payload?.warnings || []
    if (payload?.license_note) licenseNote.value = payload.license_note
  } catch (err) {
    error.value = err?.message || '搜索失败，请稍后再试'
    emit('error', { message: error.value, code: err?.code || 'ERR_SCORE_SITE', detail: err?.detail || '' })
  } finally {
    loading.value = false
  }
}

async function ensureDetail(item) {
  if (item.detail_loaded && item.image_urls?.length) return item
  const payload = await client.detail(item.detail_url, { source: item.source })
  const detail = payload?.item || payload || {}
  const urls = detail.image_urls || []
  Object.assign(item, {
    title: detail.title || item.title,
    image_urls: urls,
    image_count: urls.length,
    detail_loaded: true,
    downloadable: urls.length > 0,
    detail_error: '',
  })
  return item
}

function extensionFor(url, contentType) {
  const byUrl = /\.(gif|png|jpe?g|webp|bmp)(?:$|\?)/i.exec(url || '')
  if (byUrl) return byUrl[1].toLowerCase().replace('jpeg', 'jpg')
  const byType = {
    'image/gif': 'gif', 'image/png': 'png', 'image/jpeg': 'jpg',
    'image/webp': 'webp', 'image/bmp': 'bmp',
  }
  return byType[String(contentType || '').split(';')[0].trim().toLowerCase()] || 'img'
}

function filenameFor(item, imageUrl, contentType, index, pages) {
  const title = String(item.title || 'score').replace(/[\\/:*?"<>|]+/g, '_').trim().slice(0, 60) || 'score'
  const ext = extensionFor(imageUrl, contentType)
  return pages > 1 ? `${title}_p${index + 1}.${ext}` : `${title}.${ext}`
}

function makeFile(blob, name, type) {
  if (typeof File === 'function') {
    return new File([blob], name, { type: type || blob.type || 'image/gif', lastModified: Date.now() })
  }
  const file = blob instanceof Blob ? blob : new Blob([blob], { type: type || 'image/gif' })
  try { Object.defineProperty(file, 'name', { value: name }) } catch (_) { /* jsdom/blobs */ }
  return file
}

async function pick(item) {
  if (busy.value || picking.value) return
  picking.value = item.id
  error.value = ''
  try {
    const ready = await ensureDetail(item)
    const urls = ready.image_urls || []
    if (!urls.length) {
      throw new Error('这首曲谱没有抓到可下载的图片，请点「去原站」查看')
    }
    const index = Math.max(0, Math.min(Number(pageChoice[item.id] || 0), urls.length - 1))
    const imageUrl = urls[index]
    const result = await client.image(imageUrl, { source: item.source })
    const blob = result?.blob || result
    if (!blob || !(blob.size > 0)) throw new Error('图片下载为空，请稍后重试')
    const contentType = result?.contentType || blob.type || 'image/gif'
    const pages = urls.length
    const file = makeFile(blob, filenameFor(item, imageUrl, contentType, index, pages), contentType)
    const siteKind = item.kind || 'jianpu'
    const notation = siteKind === 'jitapu' ? 'tab' : 'jianpu'
    emit('pick-image', {
      file,
      meta: {
        title: item.title,
        detail_url: item.detail_url,
        source: item.source,
        source_label: item.source_label || selectedProvider.value?.label || item.source,
        kind: notation,
        site_kind: siteKind,
        notation,
        image_url: imageUrl,
        page: index + 1,
        pages,
        license_note: item.license_note || licenseNote.value,
      },
    })
  } catch (err) {
    const message = err?.message || '在线识别准备失败，请稍后再试'
    error.value = message
    emit('error', { message, code: err?.code || 'ERR_SCORE_SITE', detail: err?.detail || '', item })
  } finally {
    picking.value = ''
  }
}

function countLabel(item) {
  if (item.detail_error) return '图片信息获取失败'
  if (!item.detail_loaded) return '图片数待获取'
  if (!item.image_count) return '暂无可用图片'
  return `共 ${item.image_count} 张`
}
</script>

<template>
  <section class="card score-site" data-testid="score-site-panel">
    <header class="site-head">
      <div>
        <h2>在线简谱站</h2>
        <p>{{ selectedProvider?.note || '搜索在线曲谱站（无需登录），选中后抓取原图交给图片识别；抓不到时保留原站入口。' }}</p>
        <p v-if="selectedProvider?.catalog?.count" class="catalog-count">
          本地曲库已收录 {{ selectedProvider.catalog.count.toLocaleString() }} 首 · 全站可搜
        </p>
      </div>
      <span class="lic-chip">仅个人学习</span>
    </header>

    <div class="site-searchrow">
      <label class="search-box">
        <span aria-hidden="true">⌕</span>
        <input
          v-model="query"
          type="search"
          placeholder="输入曲名，如：童话、小星星、后来"
          aria-label="在线曲谱站搜索关键词"
          data-testid="score-site-q"
          :disabled="busy"
          @keydown.enter.prevent="search"
        />
      </label>
      <label class="field">
        <span>谱站</span>
        <select v-model="source" data-testid="score-site-source" :disabled="busy">
          <option v-for="p in sourceOptions" :key="p.id" :value="p.id">{{ p.label || p.id }}</option>
        </select>
      </label>
      <label class="field">
        <span>类型</span>
        <select v-model="kind" data-testid="score-site-kind" :disabled="busy">
          <option v-for="k in kindOptions" :key="k.id" :value="k.id">{{ k.label || k.id }}</option>
        </select>
      </label>
      <button class="primary" type="button" data-testid="score-site-search"
              :disabled="!canSearch" @click="search">
        {{ loading ? '搜索中…' : '搜索' }}
      </button>
    </div>

    <p v-if="providerWarning" class="hint-line">{{ providerWarning }}</p>
    <p v-if="error" class="site-error" data-testid="score-site-error">{{ error }}</p>
    <ul v-if="warnings.length" class="site-warnings">
      <li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li>
    </ul>

    <p v-if="loading" class="hint-line">正在原站搜索并读取图片信息，通常需要几秒…</p>
    <p v-else-if="!items.length && query.trim() && !error" class="hint-line">
      还没有结果。按「搜索」或回车开始；无结果时可换更短的关键词或切换类型。
    </p>

    <ul v-if="items.length" class="site-list">
      <li v-for="item in items" :key="item.id" class="site-item" data-testid="score-site-item">
        <div class="item-main">
          <div class="item-title">
            <strong :title="item.title">{{ item.title }}</strong>
            <span class="tag">{{ item.kind_label || (item.kind === 'jitapu' ? '吉他谱' : '简谱') }}</span>
          </div>
          <p class="item-meta">
            <span>{{ item.source_label || item.source }}</span>
            <span class="dot">·</span>
            <span data-testid="score-site-count">{{ countLabel(item) }}</span>
            <span v-if="item.detail_url" class="dot">·</span>
            <a v-if="item.detail_url" :href="item.detail_url" target="_blank"
               rel="noopener noreferrer" class="detail-link">原站详情</a>
          </p>
        </div>
        <div class="item-actions">
          <template v-if="item.kind !== 'jitapu'">
            <label v-if="(item.image_urls || []).length > 1" class="page-pick">
              <span>页</span>
              <select v-model.number="pageChoice[item.id]" :disabled="busy">
                <option v-for="(url, index) in item.image_urls" :key="url" :value="index">
                  第 {{ index + 1 }} 张
                </option>
              </select>
            </label>
            <button class="primary" type="button" data-testid="score-site-pick"
                    :disabled="busy || picking === item.id"
                    @click="pick(item)">
              {{ picking === item.id ? '取图中…' : '在线识别' }}
            </button>
          </template>
          <span v-else class="kind-note" data-testid="score-site-tab-note">
            六线谱暂不支持自动识别（报告已列为后续项）
          </span>
          <a class="ghost" :href="item.detail_url" target="_blank" rel="noopener noreferrer"
             data-testid="score-site-origin">去原站</a>
        </div>
      </li>
    </ul>

    <footer class="site-foot">
      <p>{{ licenseNote }}</p>
      <p class="foot-dim">{{ storeNote }} 图片识别可能不完整（尤其带歌词、多行排版），识别后可人工校正，或去原站下载清晰图。</p>
    </footer>
  </section>
</template>

<style scoped>
.score-site { padding: 16px 18px; }
.site-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 10px; }
.site-head h2 { font-size: 15px; margin: 0; color: #064e3b; }
.site-head p { font-size: 11.5px; color: var(--text-faint); margin-top: 2px; line-height: 1.6; }
.lic-chip { font-size: 10px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
.site-searchrow { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; margin-bottom: 8px; }
.search-box { display: flex; align-items: center; gap: 7px; flex: 1; min-width: 200px; border: 1px solid var(--border); border-radius: 8px; padding: 0 10px; background: #fff; color: var(--text-faint); }
.search-box input { flex: 1; border: none; padding: 8px 0; font-size: 13px; background: none; outline: none; }
.search-box input:disabled { cursor: progress; }
.site-searchrow .primary { padding: 8px 16px; }
.hint-line { font-size: 11.5px; color: var(--text-faint); margin: 6px 0; }
.site-error { font-size: 12px; color: #b91c1c; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 7px 10px; margin: 6px 0; }
.site-warnings { margin: 6px 0; padding-left: 18px; font-size: 11.5px; color: #92400e; display: grid; gap: 2px; }
.site-list { list-style: none; display: grid; gap: 6px; margin-top: 8px; }
.site-item { display: flex; justify-content: space-between; gap: 12px; align-items: center; padding: 8px 10px; border: 1px solid #eef2f1; border-radius: 9px; background: #fff; }
.site-item:hover { border-color: var(--accent-border); background: #fcfefd; }
.item-main { min-width: 0; display: grid; gap: 2px; }
.item-title { display: flex; align-items: center; gap: 6px; min-width: 0; }
.item-title strong { font-size: 13px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { flex: none; font-size: 10px; color: var(--accent-strong); background: var(--accent-pale); border: 1px solid var(--accent-border); border-radius: 999px; padding: 0 7px; }
.catalog-count { color: var(--accent-strong); font-size: 11.5px; margin-top: 2px; }
.item-meta { font-size: 11px; color: var(--text-faint); display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.dot { opacity: .6; }
.detail-link { color: var(--accent-strong); text-decoration: none; }
.detail-link:hover { text-decoration: underline; }
.item-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.item-actions .primary, .item-actions .ghost { padding: 5px 11px; font-size: 11.5px; text-decoration: none; display: inline-flex; align-items: center; }
.kind-note { font-size: 10.5px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 6px; padding: 3px 7px; max-width: 240px; line-height: 1.5; }
.page-pick { display: flex; align-items: center; gap: 3px; font-size: 10.5px; color: var(--text-faint); }
.page-pick select { font-size: 10.5px; padding: 3px 4px; border: 1px solid var(--border); border-radius: 6px; background: #fff; }
.site-foot { margin-top: 10px; border-top: 1px dashed var(--border); padding-top: 8px; display: grid; gap: 2px; }
.site-foot p { font-size: 10.5px; color: var(--text-faint); line-height: 1.6; }
.site-foot .foot-dim { color: var(--text-faint); opacity: .85; }
@media (max-width: 700px) {
  .score-site { padding: 14px; }
  .site-item { flex-direction: column; align-items: stretch; }
  .item-actions { justify-content: flex-start; }
}
</style>
