// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ReceiptsView from './ReceiptsView.vue'

it('recovers a lost receipt by draft and preserves the filter on retry and pagination', async () => {
  const answer = (body: unknown) => new Response(JSON.stringify(body))
  const requests = vi.fn()
    .mockResolvedValueOnce(answer({
      items: [{ receiptId: '21', draftId: '10', title: '新地址', outcome: 'pending' }], nextCursor: '21',
    }))
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(answer({
      items: [{ receiptId: '14', draftId: '10', title: '旧地址', outcome: 'returned' }],
    }))
  vi.stubGlobal('fetch', requests)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/drafts', '/receipts', '/receipts/:receiptId'].map(path => ({
      path, name: path.includes(':') ? 'receipt' : undefined, component: { template: '<div />' },
    })),
  })
  const view = mount(ReceiptsView, { props: { draftId: '10' }, global: { plugins: [router] } })
  try {
    await flushPromises()
    expect(view.get('a[href="/receipts/21?draftId=10"]').text()).toBe('新地址')
    await view.get('button').trigger('click')
    await flushPromises()
    await view.get('[role=alert] button').trigger('click')
    await flushPromises()
    expect(requests.mock.calls.map(([url]) => url)).toEqual([
      '/api/v1/receipts?draftId=10', '/api/v1/receipts?draftId=10&cursor=21',
      '/api/v1/receipts?draftId=10&cursor=21',
    ])
    expect(view.findAll('li')).toHaveLength(2)
    expect(view.text()).toContain('已退回')
    expect(view.find('button').exists()).toBe(false)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
