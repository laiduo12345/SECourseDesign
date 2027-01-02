// @vitest-environment jsdom
import { createPinia } from 'pinia'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { useSession } from '../session'
import HarvestView from './HarvestView.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
const key = (init: RequestInit) => new Headers(init.headers).get('Idempotency-Key')
function deferred() {
  let resolve!: (value: Response) => void
  const promise = new Promise<Response>(r => { resolve = r })
  return { promise, resolve }
}

const source = (sourceId: string) => ({ sourceId, config: { enabled: true, name: '来源' + sourceId } })
const run = (id: string, status = 'completed') => ({
  run: { runId: id, status }, batchKey: 'batch-' + id, sourceId: id,
  retries: 0, added: 1, duplicates: 0, failed: 0, pending: 0,
})
const item = (id: string) => ({ inputKey: 'item-' + id, initialOutcome: 'pending',
  receipt: { receiptId: id, outcome: 'published' } })

async function setup(request: (url: string, init: RequestInit) => Promise<Response>, admin = true) {
  vi.stubGlobal('fetch', (path: string, init: RequestInit) => {
    const url = path.slice('/api/v1'.length)
    if (url === '/sources') return json({ items: [source('1')], nextCursor: '1' })
    if (url === '/sources?cursor=1') return json({ items: [source('2')] })
    return request(url, init)
  })
  const pinia = createPinia()
  const session = useSession(pinia)
  session.roles = admin ? ['admin'] : ['member']
  const view = mount(HarvestView, { global: { plugins: [pinia], stubs: { RouterLink: true } } })
  await flushPromises()
  return { view, session }
}

it('reads all source pages and drops superseded lists and details including their cursors', async () => {
  const a = deferred(), b = deferred()
  const { view } = await setup(async url => {
    if (url.startsWith('/harvest-runs/1/items')) return a.promise
    if (url.startsWith('/harvest-runs/2/items')) return json({ items: [item('2')] })
    if (url.endsWith('sourceId=1')) return b.promise
    return json({ items: url.endsWith('sourceId=2') ? [run('2')] : [run('1'), run('2')] })
  })
  expect(view.findAll('option')).toHaveLength(3)
  const rows = view.findAll('.run')
  await rows[0].trigger('click')
  await rows[1].trigger('click')
  await flushPromises()
  a.resolve(json({ items: [item('1')], nextCursor: 'old' }))
  await flushPromises()
  expect(view.get('.detail code').text()).toBe('item-2')
  expect(view.get('.detail').text()).not.toContain('下一页')
  await view.get('select').setValue('1')
  expect(view.find('.detail').exists()).toBe(false)
  await view.get('select').setValue('2')
  await flushPromises()
  b.resolve(json({ message: '过期错误' }, 500))
  await flushPromises()
  expect(view.get('.run').text()).toContain('batch-2')
  expect(view.find('[role=alert]').exists()).toBe(false)
})

it('locks one retry, replays a lost response with its key and refreshes the same batch', async () => {
  const slow = deferred()
  const sends: RequestInit[] = []
  const { view } = await setup(async (url, init) => {
    if (url === '/harvest-runs/1/retry') {
      sends.push(init)
      if (sends.length === 1) return slow.promise
      return json(run('1', 'queued').run, 202)
    }
    if (url.includes('/items')) return json({ items: [item(sends.length > 1 ? '2' : '1')] })
    return json({ items: [run('1', sends.length > 1 ? 'queued' : 'failed')] })
  })
  await view.get('.run').trigger('click')
  const retry = view.get('.runs li button:last-child')
  await retry.trigger('click')
  await retry.trigger('click')
  expect(sends).toHaveLength(1)
  slow.resolve(json({}, 503))
  await flushPromises()
  await retry.trigger('click')
  await flushPromises()
  expect(key(sends[1])).toBe(key(sends[0]))
  expect(view.get('.detail code').text()).toBe('item-2')
  expect(view.get('.runs').text()).not.toContain('重跑')
})

it('prevents another manual run during submission, queueing and execution', async () => {
  let status = 'completed'
  const submit = vi.fn(async () => { status = 'queued'; return json(run('1', status).run, 202) })
  const { view } = await setup(async (_, init) => init.method ? submit() : json({ items: [run('1', status)] }))
  await view.get('select').setValue('1')
  await flushPromises()
  const button = view.get('.controls .primary')
  await button.trigger('click')
  await button.trigger('click')
  await flushPromises()
  expect(button.attributes('disabled')).toBeDefined()
  status = 'running'
  await view.get('.controls .actions button:last-child').trigger('click')
  await flushPromises()
  expect(button.attributes('disabled')).toBeDefined()
  expect(submit).toHaveBeenCalledOnce()
})

it('hides the controls from non-admins', async () => {
  const request = vi.fn()
  const { view } = await setup(request, false)
  expect(view.text()).toContain('仅管理员')
  expect(request).not.toHaveBeenCalled()
})
