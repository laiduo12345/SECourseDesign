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
    if (path.split('?')[0].endsWith('/comments')) return { items: [] }
    if (path.split('?')[0].endsWith('/answers')) return { items: [1,2].map(n => answer(n, n === current)) }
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
    if (path.split('?')[0].endsWith('/comments')) return { items: [] }
    if (path.split('?')[0].endsWith('/answers')) return { items: [answer(1, keys.length === 2)] }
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

it('reads one page per section, locates adoption on demand and retries only comments', async () => {
  const calls: string[] = []
  const wrapper = view(async path => {
    calls.push(path)
    if (path.includes('/comments?')) {
      if (calls.length < 3) throw new Error('offline')
      return { items: [], total: 0 }
    }
    return { items: path.includes('page=2') ? [answer(6,true)] : [answer(1,false)], total:6, adoptedPage:2 }
  })
  await flushPromises()
  expect(calls).toHaveLength(2)
  expect(wrapper.get('#answer-1').text()).toContain('答案 1')
  await wrapper.get('#answers textarea').setValue('保留输入')
  await wrapper.get('#comments [role=alert] button').trigger('click')
  await flushPromises()
  expect(calls.filter(c => c.includes('/answers?'))).toHaveLength(1)
  expect(wrapper.get<HTMLTextAreaElement>('#answers textarea').element.value).toBe('保留输入')
  await wrapper.get('.locate').trigger('click')
  await flushPromises()
  expect(calls.at(-1)).toContain('answers?page=2&limit=5')
  expect(wrapper.find('#answer-1').exists()).toBe(false)
  expect(wrapper.get('#answer-6 mark').text()).toBe('已采纳')
})

it('ignores an old post response after switching to a new question', async () => {
  let finish!: (result: unknown) => void
  const wrapper = view(async path => {
    if (path.includes('/comments?')) return {items:[]}
    if (path.includes('/1/answers')) return new Promise(resolve => { finish = resolve })
    return {items:[answer(2, false)]}
  })
  await wrapper.setProps({postId:'2'})
  await flushPromises()
  finish({items:[answer(1,true)]})
  await flushPromises()
  expect(wrapper.find('#answer-1').exists()).toBe(false)
  expect(wrapper.find('#answer-2').exists()).toBe(true)
})
