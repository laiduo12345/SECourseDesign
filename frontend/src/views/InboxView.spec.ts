// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { apiRequest } from '../api/client'
import InboxView from './InboxView.vue'

vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }) }))
vi.mock('../session', () => ({ useSession: () => ({ staff: false }) }))
vi.mock('../api/client', () => ({ apiRequest: vi.fn(), explain: () => '查询失败' }))

const request = vi.mocked(apiRequest)
const mountInbox = () => mount(InboxView, { global: { stubs: { RouterLink: true } } })
const message = {
  kind: 'reply', eventKey: 'reply/1', message: '收到回复', read: false,
  archived: false, deliveredAt: '2026-12-27T08:30:00Z',
}
function delayed(value: unknown, ms: number) {
  return new Promise(resolve => setTimeout(() => resolve(value), ms))
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  request.mockReset()
})

it('renders slow polls and continues polling without overlapping requests', async () => {
  request.mockImplementation(() => delayed({ unread: 1, items: [message] }, 5000))
  const view = mountInbox()
  try {
    await vi.advanceTimersByTimeAsync(5000)
    expect(request).toHaveBeenCalledTimes(1)
    expect(view.text()).toContain('收到回复')
    await vi.advanceTimersByTimeAsync(5000)
    expect(request).toHaveBeenCalledTimes(2)
    expect(view.get('h2').text()).toContain('1 未读')
  } finally { view.unmount() }
})

it('keeps the archive visible when the previous inbox response arrives late', async () => {
  request.mockImplementation(path => path.includes('archived=true')
    ? delayed({unread: 1, items: []}, 50)
    : delayed({unread: 1, items: [message]}, 300))
  const view = mountInbox()
  try {
    await view.get('section button').trigger('click')
    await vi.advanceTimersByTimeAsync(400)
    expect(view.text()).toContain('暂无消息')
    expect(view.text()).not.toContain('收到回复')
  } finally { view.unmount() }
})

it.each([true, false])('ignores an earlier report lookup (failed = %s)', async failed => {
  request.mockImplementation(path => {
    if (path.startsWith('/inbox')) return Promise.resolve({ items: [], unread: 0 })
    if (path === '/reports/2') return delayed({ reportId: '2', status: 'closed' }, 50)
    return delayed({ reportId: '1', status: 'accepted' }, 300).then(value => {
      if (failed) throw new Error()
      return value
    })
  })
  const view = mountInbox()
  try {
    for (const id of ['1', '2']) {
      await view.get('input').setValue(id)
      await view.get('form').trigger('submit')
    }
    await vi.advanceTimersByTimeAsync(400)
    expect(view.get('[role=status]').text()).toContain('#2 · 已结案')
    expect(view.find('[role=alert]').exists()).toBe(false)
  } finally { view.unmount() }
})
