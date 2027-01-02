// @vitest-environment jsdom
import { createPinia } from 'pinia'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { useSession } from '../session'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import PostsView from './PostsView.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
const key = (init: RequestInit) => new Headers(init.headers).get('Idempotency-Key')
function deferred() {
  let resolve!: (value: Response) => void
  const promise = new Promise<Response>(r => { resolve = r })
  return { promise, resolve }
}

const article = {
  id: '12', title: '原帖', kind: 'article', tags: [], boardId: '1',
  publishedAt: '2026-04-01T00:00:00Z', featureReason: '过程可复现', recommendedBy: '外链作者',
}
const page = (total = 1) => json({ items: total ? [article] : [], total })
async function setup(request: (url: string, init: RequestInit) => Promise<Response>, suffix = '') {
  vi.stubGlobal('fetch', (url: string, init: RequestInit) => url.endsWith('/catalog')
    ? json({ boards: [], tags: [], sources: [] }) : request(url, init))
  const pinia = createPinia()
  const session = useSession(pinia)
  session.memberId = '1'
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/', name: 'home', component: PostsView },
    { path: '/posts/:postId', name: 'post', component: { template: '<main>详情</main>' } },
  ] })
  await router.push('/?entry=featured&sort=rank' + suffix)
  const view = mount(RouterView, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { view, router, session }
}

it('renders the approval reason and undoes the same post after the list becomes empty', async () => {
  const calls: string[] = []
  let hidden = false
  const { view } = await setup(async (url, init) => {
    if (!init.method) return page(hidden ? 0 : 1)
    calls.push(init.method + ' ' + url)
    hidden = init.method === 'PUT'
    return hidden ? json({ accepted: true }) : new Response(null, { status: 204 })
  })
  expect(view.get('.reason').text()).toContain('过程可复现')
  expect(view.text()).not.toContain('外链作者')
  await view.get('.ignore').trigger('click')
  await flushPromises()
  expect(view.find('.empty').exists()).toBe(true)
  await view.get('.undo').trigger('click')
  await flushPromises()
  expect(calls).toEqual(['PUT /api/v1/me/filters/12', 'DELETE /api/v1/me/filters/12'])
  expect(view.find('.undo').exists()).toBe(false)
  expect(view.get('#post-12').text()).toBe('原帖')
})

it('keeps the row on error, suppresses double clicks and retries with the original key', async () => {
  const slow = deferred()
  const writes: RequestInit[] = []
  const { view } = await setup(async (_, init) => {
    if (!init.method) return page(writes.length > 1 ? 0 : 1)
    writes.push(init)
    return writes.length === 1 ? slow.promise : json({ accepted: true })
  })
  const button = view.get('.ignore')
  await button.trigger('click')
  await button.trigger('click')
  expect(writes).toHaveLength(1)
  slow.resolve(json({ message: '暂不可用' }, 503))
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('暂不可用')
  expect(view.find('.undo').exists()).toBe(false)
  await button.trigger('click')
  await flushPromises()
  expect(key(writes[0])).toBeTruthy()
  expect(key(writes[1])).toBe(key(writes[0]))
  expect(view.find('.undo').exists()).toBe(true)
})

it('normalizes the last visible page and keeps undo available', async () => {
  let ignored = false
  const { view, router } = await setup(async (_, init) => {
    if (init.method) { ignored = true; return json({ accepted: true }) }
    return ignored ? json({ items: [{ ...article, id: '1' }], total: 10 }) : page(11)
  }, '&page=2')
  await view.get('.ignore').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query.page).toBeUndefined()
  expect(view.find('#post-1').exists()).toBe(true)
  expect(view.find('.undo').exists()).toBe(true)
})

it.each(['leave', 'account'])('discards an old write after %s', async change => {
  const slow = deferred()
  const request = vi.fn(async (_: string, init: RequestInit) => init.method ? slow.promise : page(11))
  const { view, session, router } = await setup(request, '&page=2')
  await view.get('.ignore').trigger('click')
  if (change === 'leave') await router.push('/posts/12')
  else session.memberId = '2'
  await flushPromises()
  slow.resolve(json({ accepted: true }))
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(2)
  expect(view.find('.undo').exists()).toBe(false)
  if (change === 'leave') expect(router.currentRoute.value.path).toBe('/posts/12')
})
