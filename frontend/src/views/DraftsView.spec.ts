// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import DraftsView from './DraftsView.vue'

HTMLDialogElement.prototype.showModal = function () { this.open = true }
HTMLDialogElement.prototype.close = function () { this.open = false }

it('shows private and pending drafts, paginates, and retries deletion with the same version and key', async () => {
  const draft = { draftId: '10', version: 3, state: 'draft', updatedAt: '2026-01-01', content: { kind: 'article' } }
  const pending = { ...draft, draftId: '11', state: 'pending', content: { kind: 'external', title: '待审核链接' } }
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ items: [draft], nextCursor: 'next+page' })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ items: [pending] })))
    .mockRejectedValueOnce(new Error('response lost'))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', requests)
  const confirm = vi.spyOn(HTMLDialogElement.prototype, 'showModal')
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
    expect(requests).toHaveBeenCalledTimes(2)
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[2]?.[1].headers.get('X-Draft-Version')).toBe('3')
    await view.get('.draft-list button').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[3]).toEqual(requests.mock.calls[2])
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(view.findAll('.draft-list li')).toHaveLength(1)
    expect(view.text()).toContain('待审核链接')
    expect(view.text()).toContain('我的推荐回执')
    expect(view.text()).toContain('查看此稿推荐回执')
    expect(view.find('.draft-list button').exists()).toBe(false)
  } finally {
    view.unmount()
    confirm.mockRestore()
    vi.unstubAllGlobals()
  }
})

it('requires a new confirmation and key after a delete conflicts with a newer draft', async () => {
  const page = (version: number) => new Response(JSON.stringify({ items: [{
    draftId: '10', version, state: 'draft', updatedAt: '2026-01-01', content: { kind: 'article' },
  }] }))
  const requests = vi.fn()
    .mockResolvedValueOnce(page(1))
    .mockResolvedValueOnce(new Response('{"code":"DRAFT_VERSION_CONFLICT","message":"请重新读取"}', { status: 409 }))
    .mockResolvedValueOnce(page(2))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', requests)
  const confirm = vi.spyOn(HTMLDialogElement.prototype, 'showModal')
  const view = mount(DraftsView, { global: { stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    await view.get('.draft-list button').trigger('click')
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    await view.get('[role=alert] button').trigger('click')
    await flushPromises()
    await view.get('.draft-list button').trigger('click')
    expect(confirm).toHaveBeenCalledTimes(2)
    await view.get('dialog button').trigger('click')
    expect(requests).toHaveBeenCalledTimes(3)
    await view.get('.draft-list button').trigger('click')
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    const old = requests.mock.calls[1][1].headers
    const next = requests.mock.calls[3][1].headers
    expect(next.get('Idempotency-Key')).not.toBe(old.get('Idempotency-Key'))
    expect(next.get('X-Draft-Version')).toBe('2')
    expect(view.find('.draft-list').exists()).toBe(false)
  } finally {
    view.unmount()
    confirm.mockRestore()
    vi.unstubAllGlobals()
  }
})
