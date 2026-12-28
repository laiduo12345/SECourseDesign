// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import DraftView from './DraftView.vue'

function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/posts/:postId', name: 'post', component: { template: '<div />' } },
    ],
  })
}

it('saves a partial draft through the composer and keeps its version for the next save', async () => {
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ boards: [], tags: [], sources: [] })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ draftId: '10', version: 1 })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ draftId: '10', version: 2 })))
  vi.stubGlobal('fetch', requests)
  const view = mount(DraftView, { global: { plugins: [testRouter()], stubs: { RouterLink: true } } })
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

it('loads an existing draft and retries a lost publication response on the same draft and key', async () => {
  const result = (body: unknown) => new Response(JSON.stringify(body))
  const requests = vi.fn()
    .mockResolvedValueOnce(result({ boards: [{ id: '1', name: 'I1' }], tags: [], sources: [] }))
    .mockResolvedValueOnce(result({
      draftId: '10', version: 4, state: 'draft',
      content: { kind: 'question', title: '恢复的问题', boardId: '1', bodyMarkdown: '原稿', tags: ['Vue'] },
    }))
    .mockResolvedValueOnce(result({ draftId: '10', version: 5 }))
    .mockRejectedValueOnce(new Error('response lost'))
    .mockResolvedValueOnce(result({ postId: '10' }))
  vi.stubGlobal('fetch', requests)
  const router = testRouter()
  const view = mount(DraftView, {
    props: { draftId: '10' },
    global: { plugins: [router], stubs: { RouterLink: true } },
  })
  try {
    await flushPromises()
    expect(view.get('textarea').element.value).toBe('原稿')
    expect(view.get('select').element.value).toBe('question')
    await view.get('textarea').setValue('更新正文')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(requests.mock.calls[2]?.[0]).toBe('/api/v1/drafts/10')
    expect(requests.mock.calls[2]?.[1].headers.get('X-Draft-Version')).toBe('4')
    expect(JSON.parse(requests.mock.calls[2]?.[1].body)).toMatchObject({
      title: '恢复的问题', bodyMarkdown: '更新正文', tags: ['Vue'],
    })
    expect(requests.mock.calls[3]?.[0]).toBe('/api/v1/drafts/10/publication')
    expect(requests.mock.calls[3]?.[1].headers.get('X-Draft-Version')).toBe('5')
    expect(view.get('[role=alert]').text()).toContain('未确认')
    expect(view.get('textarea').element.disabled).toBe(true)
    await view.get('[role=alert] + button').trigger('click')
    await flushPromises()
    expect(requests.mock.calls[4]).toEqual(requests.mock.calls[3])
    expect(requests.mock.calls[4]?.[1].headers.get('X-Draft-Version')).toBe('5')
    expect(requests.mock.calls[4]?.[1].headers.get('Idempotency-Key')).toBe(
      requests.mock.calls[3]?.[1].headers.get('Idempotency-Key'),
    )
    expect(router.currentRoute.value.fullPath).toBe('/posts/10')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it.each(['pending', 'unavailable'])('does not allow saving or publishing a %s draft', async state => {
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ boards: [], tags: [], sources: [] })))
    .mockResolvedValueOnce(state === 'pending'
      ? new Response(JSON.stringify({ state, content: { kind: 'external', title: '待审核' } }))
      : new Response(JSON.stringify({ message: '草稿不存在' }), { status: 404 }))
  vi.stubGlobal('fetch', requests)
  const view = mount(DraftView, {
    props: { draftId: '12' },
    global: { plugins: [testRouter()], stubs: { RouterLink: true } },
  })
  try {
    await flushPromises()
    expect(view.find('.draft-actions').exists()).toBe(false)
    if (state === 'pending') expect(view.get('textarea').element.disabled).toBe(true)
    else expect(view.find('textarea').exists()).toBe(false)
    expect(requests).toHaveBeenCalledTimes(2)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('resolves a lost save before writing reverted content against the confirmed version', async () => {
  const saved = (version: number) => new Response(JSON.stringify({ draftId: '10', version }))
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response('{"boards":[]}'))
    .mockResolvedValueOnce(saved(1))
    .mockRejectedValueOnce(new Error('response lost'))
    .mockResolvedValueOnce(saved(2))
    .mockResolvedValueOnce(saved(3))
  vi.stubGlobal('fetch', requests)
  const view = mount(DraftView, { global: { plugins: [testRouter()], stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    for (const text of ['A', 'B', 'A']) {
      await view.get('textarea').setValue(text)
      await view.get('.draft-actions button[type=button]').trigger('click')
      await flushPromises()
    }
    const [, , lost, replay, reverted] = requests.mock.calls
    expect(replay[1].headers.get('Idempotency-Key')).toBe(lost[1].headers.get('Idempotency-Key'))
    expect(replay[1].headers.get('X-Draft-Version')).toBe('1')
    expect(replay[1].body).toBe(lost[1].body)
    expect(reverted[1].headers.get('Idempotency-Key')).not.toBe(lost[1].headers.get('Idempotency-Key'))
    expect(reverted[1].headers.get('X-Draft-Version')).toBe('2')
    expect(JSON.parse(reverted[1].body).bodyMarkdown).toBe('A')
    expect(view.get('[role=status]').text()).toContain('版本 3')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('publishes the version shown and keeps local input on a stale draft', async () => {
  const requests = vi.fn()
    .mockResolvedValueOnce(new Response('{"boards":[{"id":"1","name":"I1"}]}'))
    .mockResolvedValueOnce(new Response('{"draftId":"10","version":1}'))
    .mockResolvedValueOnce(new Response('{"code":"DRAFT_VERSION_CONFLICT","message":"草稿已更新"}', { status: 409 }))
  vi.stubGlobal('fetch', requests)
  const router = testRouter()
  const view = mount(DraftView, { global: { plugins: [router], stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    await view.get('input').setValue('标题')
    await view.get('select[id$="-boardId"]').setValue('1')
    await view.get('textarea').setValue('当前窗口的内容')
    await view.get('.draft-actions button[type=button]').trigger('click')
    await flushPromises()
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(requests.mock.calls[2][0]).toBe('/api/v1/drafts/10/publication')
    expect(requests.mock.calls[2][1].headers.get('X-Draft-Version')).toBe('1')
    expect(view.get('[role=alert]').text()).toContain('草稿已更新')
    expect(view.get('textarea').element.value).toBe('当前窗口的内容')
    expect(view.get('textarea').element.disabled).toBe(false)
    expect(router.currentRoute.value.fullPath).toBe('/')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
