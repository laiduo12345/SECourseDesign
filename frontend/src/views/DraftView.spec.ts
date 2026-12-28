// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import DraftView from './DraftView.vue'

it('saves a partial draft through the composer and keeps its version for the next save', async () => {
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ boards: [], tags: [], sources: [] })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ draftId: '10', version: 1 })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ draftId: '10', version: 2 })))
  vi.stubGlobal('fetch', requests)
  const view = mount(DraftView, { global: { stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    await view.get('select').setValue('discussion')
    await view.get('textarea').setValue('  第一段正文')
    await view.get('.draft-actions button[type=button]').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[1]?.[0]).toBe('/api/v1/drafts')
    expect(JSON.parse(requests.mock.calls[1]?.[1].body)).toEqual({
      kind: 'discussion', bodyMarkdown: '  第一段正文', tags: [],
    })
    expect(view.get('[role=status]').text()).toContain('版本 1')

    await view.get('textarea').setValue('补充第二段')
    expect(view.find('[role=status]').exists()).toBe(false)
    await view.get('.draft-actions button[type=button]').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[2]?.[0]).toBe('/api/v1/drafts/10')
    expect(requests.mock.calls[2]?.[1].method).toBe('PUT')
    expect(requests.mock.calls[2]?.[1].headers.get('X-Draft-Version')).toBe('1')
    expect(view.get('[role=status]').text()).toContain('版本 2')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
