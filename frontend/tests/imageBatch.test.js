/** Multi-image input + serial batch OMR queue.
 *
 * Covers the product path the image page uses: paste 2 images → serial queue →
 * per-image statuses → failure retry / clear. The job API is faked, so no
 * backend and no real timers are involved.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import MultiImageInput from '../src/components/MultiImageInput.vue'
import {
  asUploadFile, buildOmrForm, useBatchOmr,
} from '../src/composables/useBatchOmr.js'
import { makeResult } from './helpers.js'

function imageFile(name, { type = 'image/png', size = 2048 } = {}) {
  return new File([new Uint8Array(size)], name, { type, lastModified: 1700000000000 })
}

function paste(wrapper, files) {
  return wrapper.find('[data-testid="multi-paste-box"]').trigger('paste', {
    clipboardData: { files, items: [] },
  })
}

async function step(ms = 10) {
  await vi.advanceTimersByTimeAsync(ms)
  await nextTick()
  await Promise.resolve()
}

function statuses(wrapper) {
  return wrapper.findAll('[data-testid="batch-state"]')
    .map((node) => node.attributes('data-status'))
}

/** Small harness: the input emits files, the composable consumes them exactly
 *  like ImagePage.submit() does for a multi-image batch. */
function makeHarness(api, { intervalMs = 10 } = {}) {
  return defineComponent({
    components: { MultiImageInput },
    props: { api: { type: Object, required: true } },
    setup(props) {
      const batch = useBatchOmr({ api: props.api, intervalMs, documentRef: null })
      const submissions = []
      function onSubmit(payload) {
        submissions.push(payload)
        batch.run(payload.files, {
          notation: payload.notation, engine: payload.engine, page: payload.page,
        })
      }
      return { batch, submissions, onSubmit }
    },
    template: `<div>
      <MultiImageInput @submit="onSubmit" />
      <span class="total">{{ batch.total.value }}</span>
      <span class="done">{{ batch.done.value }}</span>
      <ul class="states">
        <li v-for="item in batch.items.value" :key="item.id" :data-name="item.name"
            :data-status="item.status" data-testid="batch-state">{{ item.status }}</li>
      </ul>
    </div>`,
  })
}

describe('MultiImageInput', () => {
  it('collects two pasted images in order and emits them on submit', async () => {
    const wrapper = mount(MultiImageInput)
    await paste(wrapper, [imageFile('one.png'), imageFile('two.png')])

    const chips = wrapper.findAll('[data-testid="multi-file"]')
    expect(chips).toHaveLength(2)
    expect(chips[0].attributes('data-name')).toBe('one.png')
    expect(chips[1].attributes('data-name')).toBe('two.png')
    expect(wrapper.find('[data-testid="multi-count"]').text()).toBe('2 张')

    await wrapper.find('[data-testid="multi-submit"]').trigger('click')
    const payload = wrapper.emitted('submit')[0][0]
    expect(payload.files.map((file) => file.name)).toEqual(['one.png', 'two.png'])
    expect(payload).toMatchObject({ notation: 'auto', engine: 'auto', page: 1 })
  })

  it('accepts multiple dropped files and ignores unsupported ones', async () => {
    const wrapper = mount(MultiImageInput)
    await wrapper.find('[data-testid="multi-editor"]').trigger('drop', {
      dataTransfer: {
        files: [
          imageFile('a.jpg', { type: 'image/jpeg' }),
          new File(['words'], 'notes.txt', { type: 'text/plain' }),
        ],
      },
    })
    expect(wrapper.findAll('[data-testid="multi-file"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="multi-notice"]').text()).toContain('忽略')
  })

  it('clears all selected files', async () => {
    const wrapper = mount(MultiImageInput)
    await paste(wrapper, [imageFile('a.png'), imageFile('b.png')])
    expect(wrapper.findAll('[data-testid="multi-file"]')).toHaveLength(2)

    await wrapper.find('[data-testid="multi-clear"]').trigger('click')
    expect(wrapper.findAll('[data-testid="multi-file"]')).toHaveLength(0)
    expect(wrapper.emitted('clear')).toHaveLength(1)
    expect(wrapper.find('[data-testid="multi-submit"]').attributes('disabled')).toBeDefined()
  })
})

describe('useBatchOmr serial queue', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('paste → queue → per-image status, strictly serial and one failure', async () => {
    const firstPage = makeResult({ title: '第一页' })
    let startCount = 0
    let j1Polls = 0
    let j2Polls = 0
    const api = {
      startJob: vi.fn(async () => {
        startCount += 1
        return { job_id: `j${startCount}`, status: 'queued', kind: 'omr' }
      }),
      getJob: vi.fn(async (id) => {
        if (id === 'j1') {
          j1Polls += 1
          return j1Polls === 1
            ? { status: 'running', stage: 'recognize', progress: 0.4, message: '识别中' }
            : { status: 'succeeded', stage: 'done', progress: 1, result: firstPage }
        }
        j2Polls += 1
        return j2Polls === 1
          ? { status: 'running', stage: 'recognize', progress: 0.3, message: '识别中' }
          : { status: 'failed', message: '图片太模糊', error: { code: 'ERR_OMR', message: '图片太模糊' } }
      }),
      cancelJob: vi.fn(async () => ({ cancelled: true })),
    }

    const wrapper = mount(makeHarness(api), { props: { api } })
    await paste(wrapper, [imageFile('p1.png'), imageFile('p2.png')])
    await wrapper.find('[data-testid="multi-submit"]').trigger('click')
    await nextTick()

    expect(api.startJob).toHaveBeenCalledTimes(1)
    expect(statuses(wrapper)).toEqual(['running', 'queued'])
    expect(wrapper.find('.total').text()).toBe('2')

    await step()
    expect(statuses(wrapper)).toEqual(['running', 'queued'])
    expect(wrapper.vm.batch.items.value[0].progress).toBeCloseTo(0.4)

    await step()
    expect(statuses(wrapper)).toEqual(['succeeded', 'running'])
    expect(api.startJob).toHaveBeenCalledTimes(2)

    await step()
    await step()
    expect(statuses(wrapper)).toEqual(['succeeded', 'failed'])
    expect(wrapper.vm.batch.results.value.map((entry) => entry.name)).toEqual(['p1.png'])
    expect(wrapper.vm.batch.items.value[1].error.message).toBe('图片太模糊')
    expect(wrapper.vm.batch.done.value).toBe(true)
    expect(wrapper.find('.done').text()).toBe('true')
  })

  it('retries a failed image and keeps the successful pages', async () => {
    let startCount = 0
    const pageOne = makeResult({ title: '第一页' })
    const pageTwo = makeResult({ title: '第二页' })
    const api = {
      startJob: vi.fn(async () => {
        startCount += 1
        return { job_id: `j${startCount}`, status: 'queued', kind: 'omr' }
      }),
      getJob: vi.fn(async (id) => {
        if (id === 'j1') return { status: 'succeeded', stage: 'done', progress: 1, result: pageOne }
        if (id === 'j2') return { status: 'failed', message: '超时', error: { code: 'ERR_TIMEOUT', message: '超时' } }
        return { status: 'succeeded', stage: 'done', progress: 1, result: pageTwo }
      }),
      cancelJob: vi.fn(async () => ({ cancelled: true })),
    }

    const wrapper = mount(makeHarness(api), { props: { api } })
    await paste(wrapper, [imageFile('p1.png'), imageFile('p2.png')])
    await wrapper.find('[data-testid="multi-submit"]').trigger('click')
    await nextTick()

    await step() // j1 succeeds, j2 starts
    await step() // j2 fails
    expect(statuses(wrapper)).toEqual(['succeeded', 'failed'])
    expect(wrapper.vm.batch.results.value).toHaveLength(1)

    wrapper.vm.batch.retry(1)
    await nextTick()
    expect(statuses(wrapper)).toEqual(['succeeded', 'running'])
    await step()
    expect(statuses(wrapper)).toEqual(['succeeded', 'succeeded'])
    expect(wrapper.vm.batch.results.value.map((entry) => entry.name)).toEqual(['p1.png', 'p2.png'])
    expect(wrapper.vm.batch.results.value[1].result.score.title).toBe('第二页')
  })

  it('cancel stops the running job and the remaining queue', async () => {
    const api = {
      startJob: vi.fn(async () => ({ job_id: 'j1', status: 'queued', kind: 'omr' })),
      getJob: vi.fn(async () => ({ status: 'running', progress: 0.2, message: '识别中' })),
      cancelJob: vi.fn(async () => ({ cancelled: true })),
    }

    const wrapper = mount(makeHarness(api), { props: { api } })
    await paste(wrapper, [imageFile('p1.png'), imageFile('p2.png')])
    await wrapper.find('[data-testid="multi-submit"]').trigger('click')
    await nextTick()
    await step()

    await wrapper.vm.batch.cancel()
    await nextTick()
    expect(api.cancelJob).toHaveBeenCalledWith('j1')
    expect(api.startJob).toHaveBeenCalledTimes(1)
    expect(statuses(wrapper)).toEqual(['cancelled', 'cancelled'])
    expect(wrapper.vm.batch.done.value).toBe(true)

    await step(100)
    expect(statuses(wrapper)).toEqual(['cancelled', 'cancelled'])
  })

  it('builds the same OMR FormData for one image', () => {
    const file = imageFile('page.png')
    const form = buildOmrForm(file, {
      notation: 'jianpu', engine: 'jianpu', page: 2, options: {},
    })
    expect(form.get('file')).toBeInstanceOf(File)
    expect(form.get('file').name).toBe('page.png')
    expect(form.get('notation')).toBe('jianpu')
    expect(form.get('engine')).toBe('jianpu')
    expect(form.get('page')).toBe('2')
    expect(form.get('source_instrument')).toBe('auto')
    expect(JSON.parse(form.get('options'))).toBeTypeOf('object')
  })

  it('startFiles accepts Blobs (ScoreSitePanel pick-image entry)', async () => {
    const api = {
      startJob: vi.fn(async () => ({ job_id: 'j9', status: 'queued', kind: 'omr' })),
      getJob: vi.fn(async () => ({
        status: 'succeeded', stage: 'done', progress: 1,
        result: makeResult({ title: '在线谱' }),
      })),
      cancelJob: vi.fn(async () => ({ cancelled: true })),
    }
    const batch = useBatchOmr({ api, intervalMs: 10, documentRef: null })
    const blob = new Blob(['png'], { type: 'image/png' })
    const ready = batch.startFiles([blob], { notation: 'jianpu', engine: 'jianpu' })
    await step()
    await ready

    expect(api.startJob).toHaveBeenCalledTimes(1)
    const form = api.startJob.mock.calls[0][1]
    expect(form.get('notation')).toBe('jianpu')
    expect(batch.items.value[0].name).toBe('粘贴图片 1.png')
    expect(batch.results.value).toHaveLength(1)
    expect(batch.items.value[0].file).toBeInstanceOf(File)
    expect(asUploadFile(blob)).toBeInstanceOf(File)
  })
})
