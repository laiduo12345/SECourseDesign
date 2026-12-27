// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import DraftsView from './DraftsView.vue'

it('shows private and pending drafts, paginates, and retries deletion with the same version and key', async () => {
  const draft = { draftId: '10', version: 3, state: 'draft', updatedAt: '2026-01-01', content: { kind: 'article' } }
  const pending = { ...draft, draftId: '11', state: 'pending', content: { kind: 'external', title: '待审核链接' } }
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ items: [draft], nextCursor: 'next+page' })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ items: [pending] })))
    .mockRejectedValueOnce(new Error('response lost'))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', requests)
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
  const view = mount(DraftsView, {
    global: { stubs: { RouterLink: { props: ['to'], template: '<a><slot /></a>' } } },
  })
  try {
    await flushPromises()
    expect(view.text()).toContain('未命名草稿')
    const more = view.findAll('button').find(button => button.text() === '加载更多')
    await more?.trigger('click')
    await flushPromises()
    expect(requests.mock.calls[1]?.[0]).toBe('/api/v1/drafts?cursor=next%2Bpage')
    expect(view.findAll('.draft-list li')).toHaveLength(2)
    expect(view.findAll('.draft-list button')).toHaveLength(1)
    await view.get('.draft-list button').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[2]?.[1].headers.get('X-Draft-Version')).toBe('3')
    await view.get('.draft-list button').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[3]).toEqual(requests.mock.calls[2])
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(view.findAll('.draft-list li')).toHaveLength(1)
    expect(view.text()).toContain('待审核链接')
    expect(view.find('.draft-list button').exists()).toBe(false)
  } finally {
    view.unmount()
    confirm.mockRestore()
    vi.unstubAllGlobals()
  }
})
