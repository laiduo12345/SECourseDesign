// @vitest-environment jsdom
import { createPinia } from 'pinia'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { useSession } from '../session'
import SourcesView from './SourcesView.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
const key = (init: RequestInit) => new Headers(init.headers).get('Idempotency-Key')

const source = {
  sourceId: '1', config: {
    name: '周刊', domain: '数据库', feedUrl: 'https://example.org/rss', protocol: 'rss',
    reputation: 80, intervalMinutes: 60, enabled: true, defaultBoardId: '1', policy: 'auto',
  },
}

async function setup(admin = true) {
  const writes: RequestInit[] = []
  let saved = source
  const send = vi.fn(async (url: string, init: RequestInit) => {
    if (url.endsWith('/catalog')) return json({ boards: [{ id: '1', name: '开发' }] })
    if (!init.method) return json({ items: url.includes('/sources') ? [saved] : [] })
    writes.push(init)
    if (admin) {
      saved = { ...source, config: JSON.parse(String(init.body)) }
      return json(saved)
    }
    if (writes.length === 1) throw Error('lost response')
    return json({ accepted: true })
  })
  vi.stubGlobal('fetch', send)
  const pinia = createPinia()
  useSession(pinia).roles = admin ? ['admin'] : ['member']
  const view = mount(SourcesView, { global: { plugins: [pinia] } })
  await flushPromises()
  return { view, writes, send }
}

it('locks shortcuts while editing, explicitly clears the board and reads back a disabled source', async () => {
  const { view, writes } = await setup()
  const edit = () => view.get('ul.sources button:first-child').trigger('click')
  await edit()
  const toggle = view.get('ul.sources button:last-child')
  expect(toggle.attributes('disabled')).toBeDefined()
  await toggle.trigger('click')
  expect(writes).toHaveLength(0)
  const form = view.get('[aria-labelledby="form-heading"] form')
  await form.findAll('select')[1].setValue('')
  await form.get('input[type=checkbox]').setValue(false)
  await form.trigger('submit')
  await flushPromises()
  expect(JSON.parse(String(writes[0].body))).toMatchObject({ defaultBoardId: null, enabled: false })
  await edit()
  expect(view.findAll('select')[1].element.value).toBe('')
  expect(view.get<HTMLInputElement>('.check input').element.checked).toBe(false)
})

it('keeps invalid inputs, enforces bounds and defaults new sources to review', async () => {
  const { view, writes, send } = await setup()
  await view.get('[aria-labelledby=sources-heading] .primary').trigger('click')
  const form = view.get('[aria-labelledby=form-heading] form')
  const inputs = form.findAll('input')
  for (const [i, value] of ['新源', 'https://example.org/rss', '数据库', '0', '101'].entries()) {
    await inputs[i].setValue(value)
  }
  await form.trigger('submit')
  expect(form.text()).toContain('2147483647')
  await inputs[3].setValue('30')
  await form.trigger('submit')
  expect(form.text()).toContain('0 至 100')
  expect(writes).toHaveLength(0)
  await inputs[4].setValue('90')
  send.mockResolvedValueOnce(json({ message: '已存在' }, 409))
  await form.trigger('submit')
  await flushPromises()
  expect(form.text()).toContain('已存在')
  expect(inputs[3].element.value).toBe('30')
  await form.trigger('submit')
  await flushPromises()
  expect(JSON.parse(String(writes[0].body)).policy).toBe('review')
})

it('lets a member replay a lost suggestion exactly once with the same key', async () => {
  const { view, writes, send } = await setup(false)
  expect(send).not.toHaveBeenCalled()
  expect(view.find('ul.sources').exists()).toBe(false)
  await view.get('input').setValue('https://example.org/feed')
  await view.get('textarea').setValue('理由')
  const submit = async () => { await view.get('form').trigger('submit'); await flushPromises() }
  await submit()
  expect(view.get('textarea').element.value).toBe('理由')
  await submit()
  expect(key(writes[0])).toBeTruthy()
  expect(key(writes[1])).toBe(key(writes[0]))
  expect(writes[1].body).toBe(writes[0].body)
  expect(view.text()).toContain('建议已提交')
})
