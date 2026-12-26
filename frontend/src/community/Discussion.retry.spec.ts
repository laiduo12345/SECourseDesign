// @vitest-environment jsdom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it } from 'vitest'
import Discussion from './Discussion.vue'

function view(request: (path: string, options?: RequestInit) => Promise<unknown>) {
  return mount(Discussion, {props: {
    postId: '1', question: true, canWrite: true, isAuthor: true,
    request: request as <T>(path: string, options?: RequestInit) => Promise<T>
  }})
}

function answer(answerNo: number, adopted: boolean) {
  return { answerNo, adopted, authorId: '2', body: String(answerNo) }
}

it('treats A after B as a fresh choice even if the first A response was lost', async () => {
  let current = 0
  const receipts = new Map<string, number>()
  const wrapper = view(async (path, options) => {
    if (path.endsWith('/comments')) return { items: [] }
    if (path.endsWith('/answers')) return { items: [1,2].map(n => answer(n, n === current)) }
    const key = new Headers(options!.headers).get('Idempotency-Key')!
    if (!receipts.has(key)) {
      current = JSON.parse(String(options!.body)).answerNo
      receipts.set(key, current)
      if (receipts.size === 1) throw new Error('response lost after commit')
    }
    return { answerNo: receipts.get(key) }
  })
  await flushPromises()
  for (const n of [1,2,1]) {
    await wrapper.findAll('article')[n-1].get('button').trigger('click')
    await flushPromises()
    expect(current).toBe(n)
    expect(wrapper.findAll('article')[n-1].get('mark').text()).toBe('已采纳')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  }
  expect(receipts.size).toBe(3)
})

it('keeps the key on a retry when the first request did not commit', async () => {
  const keys: string[] = []
  const wrapper = view(async (path, options) => {
    if (path.endsWith('/comments')) return { items: [] }
    if (path.endsWith('/answers')) return { items: [answer(1, keys.length === 2)] }
    keys.push(new Headers(options!.headers).get('Idempotency-Key')!)
    if (keys.length === 1) throw new Error('offline')
    return { answerNo: 1 }
  })
  await flushPromises()
  for (let n = 0; n < 2; n++) {
    await wrapper.get('article button').trigger('click')
    await flushPromises()
  }
  expect(keys[0]).toBeTruthy()
  expect(keys[0]).toBe(keys[1])
  expect(wrapper.findAll('mark')).toHaveLength(1)
})

it('discards partial answers and restarts on a stale adoption cursor', async () => {
  let starts = 0
  const wrapper = view(async path => {
    if (path.endsWith('/comments')) return { items: [] }
    if (path.endsWith('/answers')) {
      starts++
      return { items: [answer(1, starts === 1)], nextCursor: '1:' + starts }
    }
    if (starts === 1) throw new Error('STALE_CURSOR')
    return { items: [answer(2, true)] }
  })
  await flushPromises()
  expect(starts).toBe(2)
  expect(wrapper.findAll('mark')).toHaveLength(1)
  expect(wrapper.findAll('article')[1].get('mark').text()).toBe('已采纳')
})
