/** ScoreSitePanel: search -> cards -> proxy image -> emit pick-image.
 *
 * The component is mounted with a fake ``api`` prop; no network/backend needed.
 * This also pins the ImagePage integration contract from the Lead:
 * ``pick-image`` = ``{file: File, meta: {... kind: 'jianpu'|'tab' ...}}``.
 */
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ScoreSitePanel from '../src/components/ScoreSitePanel.vue'

const LICENSE = '仅限个人学习/研究使用；版权归原站与作者所有。'
const DETAIL = 'https://www.jianpujia.com/jianpu/436573.html'
const IMG_A = 'https://image.jianpujia.com/jianpudq/jianpu70/a.gif'
const IMG_B = 'https://image.jianpujia.com/jianpudq/jianpu70/b.gif'

function jianpuItem(overrides = {}) {
  return {
    id: 'jianpujia:jianpu:436573',
    title: '童话_吴寅飞版简谱_光良演唱',
    source: 'jianpujia',
    source_label: '简谱之家',
    kind: 'jianpu',
    kind_label: '简谱',
    detail_url: DETAIL,
    image_urls: [IMG_A, IMG_B],
    image_count: 2,
    detail_loaded: true,
    downloadable: true,
    license_note: LICENSE,
    ...overrides,
  }
}

function makeApi({ items = [jianpuItem()], detailItem = null, searchError = null, imageError = null } = {}) {
  return {
    providers: vi.fn(async () => ({
      schema: 'harp-score-sites/v1',
      providers: [{
        id: 'jianpujia', label: '简谱之家', homepage: 'https://www.jianpujia.com/',
        license_note: LICENSE, searchable: true, direct_image: true,
        kinds: [{ id: 'jianpu', label: '简谱' }, { id: 'jitapu', label: '吉他谱' }],
      }],
      license_note: LICENSE,
    })),
    search: vi.fn(async () => {
      if (searchError) throw searchError
      return { items, warnings: [], license_note: LICENSE }
    }),
    detail: vi.fn(async () => {
      if (detailItem) return { item: detailItem }
      return { item: { ...jianpuItem(), image_urls: [IMG_A], image_count: 1 } }
    }),
    image: vi.fn(async () => {
      if (imageError) throw imageError
      return {
        blob: new Blob([new Uint8Array([71, 73, 70, 56, 57, 97])], { type: 'image/gif' }),
        contentType: 'image/gif',
      }
    }),
  }
}

async function searchFor(wrapper, query = '童话') {
  await wrapper.find('[data-testid="score-site-q"]').setValue(query)
  await wrapper.find('[data-testid="score-site-search"]').trigger('click')
  await flushPromises()
}

describe('ScoreSitePanel online score site', () => {
  it('searches with source/kind and renders result cards with origin link', async () => {
    const api = makeApi()
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()

    await searchFor(wrapper)

    expect(api.search).toHaveBeenCalledTimes(1)
    expect(api.search).toHaveBeenCalledWith({
      q: '童话', source: 'jianpujia', kind: 'jianpu', limit: 12,
    })
    expect(wrapper.text()).toContain('童话_吴寅飞版简谱_光良演唱')
    expect(wrapper.text()).toContain('共 2 张')
    const origin = wrapper.find('[data-testid="score-site-origin"]')
    expect(origin.exists()).toBe(true)
    expect(origin.attributes('href')).toBe(DETAIL)
    expect(origin.attributes('target')).toBe('_blank')
  })

  it('fetches a proxied image and emits pick-image with a File + notation meta', async () => {
    const api = makeApi()
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()
    await searchFor(wrapper)

    await wrapper.find('[data-testid="score-site-pick"]').trigger('click')
    await flushPromises()

    expect(api.detail).not.toHaveBeenCalled() // image_urls were prefetched
    expect(api.image).toHaveBeenCalledWith(IMG_A, { source: 'jianpujia' })
    const events = wrapper.emitted('pick-image')
    expect(events).toBeTruthy()
    const { file, meta } = events[0][0]
    expect(file).toBeInstanceOf(File)
    expect(file.name).toBe('童话_吴寅飞版简谱_光良演唱_p1.gif')
    expect(file.type).toBe('image/gif')
    expect(file.size).toBe(6)
    expect(meta).toMatchObject({
      title: '童话_吴寅飞版简谱_光良演唱',
      detail_url: DETAIL,
      source: 'jianpujia',
      source_label: '简谱之家',
      kind: 'jianpu',
      site_kind: 'jianpu',
      notation: 'jianpu',
      image_url: IMG_A,
      page: 1,
      pages: 2,
      license_note: LICENSE,
    })
  })

  it('keeps origin link but hides online recognition for guitar tabs', async () => {
    const item = jianpuItem({
      id: 'jianpujia:jitapu:462654', title: '童话吉他谱_光良', kind: 'jitapu',
      kind_label: '吉他谱', detail_url: 'https://www.jianpujia.com/jitapu/462654.html',
      image_urls: [], image_count: null, detail_loaded: false, downloadable: false,
    })
    const api = makeApi({ items: [item] })
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()
    await searchFor(wrapper)

    expect(wrapper.text()).toContain('童话吉他谱_光良')
    expect(wrapper.text()).toContain('六线谱暂不支持自动识别')
    expect(wrapper.findAll('[data-testid="score-site-pick"]')).toHaveLength(0)
    // no click => no detail/image work; the origin link is the fallback
    expect(api.detail).not.toHaveBeenCalled()
    expect(api.image).not.toHaveBeenCalled()
    const origin = wrapper.find('[data-testid="score-site-origin"]')
    expect(origin.exists()).toBe(true)
    expect(origin.attributes('href')).toBe(item.detail_url)
  })

  it('lets the user pick page 2 of a multi-image score', async () => {
    const api = makeApi()
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()
    await searchFor(wrapper)

    await wrapper.find('.page-pick select').setValue('1')
    await wrapper.find('[data-testid="score-site-pick"]').trigger('click')
    await flushPromises()

    expect(api.image).toHaveBeenCalledWith(IMG_B, { source: 'jianpujia' })
    const { file, meta } = wrapper.emitted('pick-image')[0][0]
    expect(meta.page).toBe(2)
    expect(file.name).toBe('童话_吴寅飞版简谱_光良演唱_p2.gif')
  })

  it('shows and emits a friendly search error', async () => {
    const api = makeApi({ searchError: Object.assign(new Error('连接简谱之家失败，请检查本站网络后重试'), { code: 'ERR_SCORE_SITE_UPSTREAM' }) })
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()
    await searchFor(wrapper)

    expect(wrapper.find('[data-testid="score-site-error"]').text())
      .toContain('连接简谱之家失败')
    const errors = wrapper.emitted('error')
    expect(errors).toBeTruthy()
    expect(errors[0][0].code).toBe('ERR_SCORE_SITE_UPSTREAM')
  })

  it('keeps the origin link visible when the image proxy fails', async () => {
    const api = makeApi({ imageError: new Error('图片下载失败，请点「去原站」查看') })
    const wrapper = mount(ScoreSitePanel, { props: { api } })
    await flushPromises()
    await searchFor(wrapper)

    await wrapper.find('[data-testid="score-site-pick"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="score-site-error"]').text()).toContain('图片下载失败')
    expect(wrapper.emitted('pick-image')).toBeFalsy()
    expect(wrapper.emitted('error')).toBeTruthy()
    const origin = wrapper.find('[data-testid="score-site-origin"]')
    expect(origin.exists()).toBe(true)
    expect(origin.attributes('href')).toBe(DETAIL)
  })
})
