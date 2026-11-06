import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import LibrarySearch from '../src/components/LibrarySearch.vue'

function apiReturn(payload) {
  return { searchLibrary: vi.fn(async () => payload) }
}

describe('LibrarySearch Chinese/B-tier UX', () => {
  it('shows origin-site cards instead of an empty state when A has no hits', async () => {
    const api = apiReturn({
      schema: 'harp-library/v1',
      query: '伍佰',
      total: 0,
      results: [],
      external_results: [],
      search_cards: [
        { provider: 'musescore', label: 'MuseScore.com', url: 'https://musescore.com/sheetmusic?text=x', note: '中文曲名也能搜' },
        { provider: 'ccguitar', label: '虫虫钢琴', url: 'https://www.ccguitar.cn/search.php?keyword=x', note: '中文流行钢琴谱' },
      ],
      suggestions: ['Wu Bai'],
    })
    const wrapper = mount(LibrarySearch, { props: { api } })
    await flushPromises()
    expect(wrapper.text()).toContain('MuseScore.com')
    expect(wrapper.text()).toContain('虫虫钢琴')
    expect(wrapper.text()).toContain('去原站搜索')
    expect(wrapper.text()).toContain('公版库没有收录')
    expect(wrapper.text()).not.toContain('没有匹配的曲目')
  })

  it('renders Chinese B rows and the alias-match hint', async () => {
    const api = apiReturn({
      schema: 'harp-library/v1',
      query: '小星星',
      total: 1,
      matched_query: 'Twinkle Twinkle Little Star',
      results: [{
        id: 'p1', tier: 'A', title: 'Twinkle Twinkle Little Star',
        composer: 'Traditional', provider: 'pdmx', license: 'Public Domain',
        convertible: true,
      }],
      external_results: [{
        id: 'b1', tier: 'B', title: '突然的自我', composer: '伍佰',
        provider: 'musescore', license_note: '原站搜索',
        page_url: 'https://musescore.com/sheetmusic?text=x',
      }],
      search_cards: [{ provider: 'musescore', label: 'MuseScore.com', url: 'https://x', note: 'n' }],
      suggestions: [],
    })
    const wrapper = mount(LibrarySearch, { props: { api } })
    await flushPromises()
    expect(wrapper.text()).toContain('Twinkle Twinkle Little Star')
    expect(wrapper.text()).toContain('突然的自我')
    expect(wrapper.text()).toContain('已按别名匹配')
    expect(wrapper.text()).toContain('伍佰')
  })
})
