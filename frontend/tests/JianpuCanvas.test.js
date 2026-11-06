import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import JianpuCanvas from '../src/components/JianpuCanvas.vue'
import { makeResult } from './helpers.js'

function layoutOf(result) {
  return result.layers.jianpu.layout
}

describe('JianpuCanvas', () => {
  it('renders layout items and hitboxes', () => {
    const layout = layoutOf(makeResult())
    const wrapper = mount(JianpuCanvas, { props: { layout } })
    expect(wrapper.find('[data-testid="jianpu-svg"]').exists()).toBe(true)
    expect(wrapper.findAll('.jp-digit').length).toBe(2)
    expect(wrapper.findAll('.jp-hit').length).toBe(2)
  })

  it('emits the event index on hitbox click and highlights current/selected', async () => {
    const layout = layoutOf(makeResult())
    const wrapper = mount(JianpuCanvas, { props: { layout, currentIndex: 1 } })
    expect(wrapper.find('.jp-active-box').exists()).toBe(true)
    await wrapper.findAll('.jp-hit')[0].trigger('click')
    expect(wrapper.emitted('select')[0]).toEqual([0])
    expect(wrapper.emitted('note-click')[0]).toEqual([0])
  })

  it('shows an empty state when layout is missing', () => {
    const wrapper = mount(JianpuCanvas, { props: { layout: null } })
    expect(wrapper.find('.canvas-empty').exists()).toBe(true)
    expect(wrapper.find('[data-testid="jianpu-svg"]').exists()).toBe(false)
  })
})
