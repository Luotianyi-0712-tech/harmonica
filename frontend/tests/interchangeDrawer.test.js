import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import InterchangeDrawer from '../src/components/InterchangeDrawer.vue'
import { makeResult } from './helpers.js'

function makeApi() {
  return {
    interchange: vi.fn(async () => makeResult({ title: '互转结果' })),
    render: vi.fn(async () => makeResult({ title: '重渲染' })),
    importScore: vi.fn(),
  }
}

describe('InterchangeDrawer', () => {
  it('submits text and shows the fidelity report', async () => {
    const api = makeApi()
    const wrapper = mount(InterchangeDrawer, {
      props: { open: true, api },
      global: { stubs: { Transition: false } },
    })
    const textarea = wrapper.find('[data-testid="source-text"]')
    expect(textarea.exists()).toBe(true)
    await textarea.setValue('4B 5D 6B')
    await wrapper.find('[data-testid="source-submit"]').trigger('click')
    await flushPromises()
    expect(api.interchange).toHaveBeenCalledWith(
      expect.objectContaining({ text: '4B 5D 6B' }),
      expect.anything(),
    )
    expect(wrapper.find('[data-testid="drawer-fidelity"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('节奏保真')
  })

  it('requires confirmation before applying to the current page', async () => {
    const api = makeApi()
    const wrapper = mount(InterchangeDrawer, { props: { open: true, api } })
    await wrapper.find('[data-testid="source-text"]').setValue('1 2 3')
    await wrapper.find('[data-testid="source-submit"]').trigger('click')
    await flushPromises()
    const applyButton = wrapper.findAll('button').find((b) => b.text().includes('应用到当前结果'))
    expect(applyButton).toBeTruthy()
    await applyButton.trigger('click')
    expect(wrapper.emitted('apply')).toBeFalsy()
    expect(wrapper.text()).toContain('确定覆盖当前工作台')
    await wrapper.find('[data-testid="drawer-apply-confirm"]').trigger('click')
    expect(wrapper.emitted('apply')).toHaveLength(1)
    expect(wrapper.emitted('apply')[0][0].score.title).toBe('互转结果')
  })
})
