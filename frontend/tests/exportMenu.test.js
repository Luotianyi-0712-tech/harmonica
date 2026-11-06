import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import ExportMenu from '../src/components/ExportMenu.vue'

const result = {
  result_id: 'sha256:test',
  score: { title: '测试曲', fifths: 0, tempo: 96, meter: '4/4' },
  target: { backend: 'chromatic' },
}

describe('ExportMenu', () => {
  it('runs the exporter and downloads the blob', async () => {
    const exporter = vi.fn(async ({ format }) => ({
      blob: new Blob(['x']), filename: `out.${format}`,
    }))
    const downloader = vi.fn()
    const wrapper = mount(ExportMenu, {
      props: { result, canExport: true, exporter, downloader },
    })
    await wrapper.find('[data-testid="export-toggle"]').trigger('click')
    const buttons = wrapper.findAll('.export-pop button')
    const textButton = buttons.find((b) => b.text().includes('文本 tab'))
    expect(textButton).toBeTruthy()
    await textButton.trigger('click')
    await vi.waitFor(() => expect(exporter).toHaveBeenCalled())
    expect(exporter).toHaveBeenCalledWith(expect.objectContaining({ format: 'text' }))
    expect(downloader).toHaveBeenCalledWith(expect.any(Blob), 'out.text')
  })

  it('is disabled and shows the gate reason when reviews are pending', async () => {
    const exporter = vi.fn()
    const wrapper = mount(ExportMenu, {
      props: { result, canExport: false, reason: '还有 1 条复核未确认', exporter },
    })
    expect(wrapper.find('[data-testid="export-toggle"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('.export-gate').text()).toContain('复核')
    await wrapper.find('[data-testid="export-toggle"]').trigger('click')
    expect(wrapper.find('.export-pop').exists()).toBe(false)
    expect(exporter).not.toHaveBeenCalled()
  })
})
