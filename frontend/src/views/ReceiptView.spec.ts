// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ReceiptView from './ReceiptView.vue'

it('reads a bookmarked receipt and refreshes it without exposing an unavailable post', async () => {
  const result = (body: unknown) => new Response(JSON.stringify(body))
  const requests = vi.fn()
    .mockResolvedValueOnce(result({ receiptId: '21', outcome: 'pending', candidateId: '3' }))
    .mockResolvedValueOnce(result({ receiptId: '21', outcome: 'returned', reason: '需要补充来源' }))
    .mockResolvedValueOnce(result({ receiptId: '21', outcome: 'linked', postId: '44' }))
    .mockResolvedValueOnce(result({ receiptId: '21', outcome: 'linked' }))
  vi.stubGlobal('fetch', requests)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/submit', component: { template: '<div />' } },
      { path: '/receipts', component: { template: '<div />' } },
      { path: '/receipts/:receiptId', component: { template: '<div />' } },
      { path: '/drafts/:draftId', component: { template: '<div />' } },
      { path: '/posts/:postId', component: { template: '<div />' }, name: 'post' },
    ],
  })
  await router.push('/receipts/21?draftId=10')
  const view = mount(ReceiptView, { props: { receiptId: '21' }, global: { plugins: [router] } })
  try {
    await flushPromises()
    expect(view.get('[role=status]').text()).toContain('待审核')
    expect(view.find('a[href="/drafts/10"]').exists()).toBe(true)
    expect(view.find('a[href^="/posts/"]').exists()).toBe(false)
    await view.get('button').trigger('click')
    await flushPromises()
    expect(view.get('[role=status]').text()).toContain('需要补充来源')
    await view.get('button').trigger('click')
    await flushPromises()
    expect(view.get('a[href="/posts/44"]').text()).toBe('查看原文帖')
    await view.get('button').trigger('click')
    await flushPromises()
    expect(view.find('a[href^="/posts/"]').exists()).toBe(false)
    expect(requests.mock.calls.map(([path]) => path)).toEqual(Array(4).fill('/api/v1/receipts/21'))
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
