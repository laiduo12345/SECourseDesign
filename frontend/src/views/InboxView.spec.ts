// @vitest-environment jsdom
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { apiRequest } from '../api/client'
import InboxView from './InboxView.vue'

vi.mock('../session', () => ({ useSession: () => ({ staff: false }) }))
vi.mock('../api/client', () => ({ apiRequest: vi.fn(), explain: () => '查询失败' }))

const request = vi.mocked(apiRequest)
async function mountInbox(url = '/inbox') {
  const router = createRouter({ history:createMemoryHistory(), routes:[
    {path:'/inbox',component:InboxView}, {path:'/posts/:postId',component:{template:'<main/>'}},
  ]})
  await router.push(url)
  return mount(InboxView,{global:{plugins:[router]}})
}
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
  const view = await mountInbox()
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
  const view = await mountInbox()
  try {
    await view.get('nav a[href*="archive"]').trigger('click')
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
  const view = await mountInbox('/inbox?tab=reports')
  try {
    for (const id of ['1', '2']) {
      await view.get('input').setValue(id)
      await view.get('form').trigger('submit')
      await vi.advanceTimersByTimeAsync(1)
    }
    await vi.advanceTimersByTimeAsync(400)
    expect(view.get('[role=status]').text()).toContain('#2 · 已结案')
    expect(view.find('[role=alert]').exists()).toBe(false)
  } finally { view.unmount() }
})

it('links public targets and requests unread pages from the server', async () => {
  request.mockResolvedValue({items:[{...message,postId:'3',postTitle:'并发控制'},
    {...message,eventKey:'reply/4',objectKey:'post/4'}],unread:2})
  const view = await mountInbox('/inbox?tab=unread')
  try {
    await vi.advanceTimersByTimeAsync(1)
    expect(request.mock.calls[0][0]).toContain('unreadOnly=true')
    expect(view.get('article a').attributes('href')).toBe('/posts/3#comments')
    expect(view.text()).toContain('原内容暂不可访问')
  } finally { view.unmount() }
})
it('links a featured post only while the server still returns its public target', async () => {
  const featured = { ...message, kind: 'featured', message: '你的帖子已入选精选。' }
  request.mockResolvedValue({ items: [
    { ...featured, eventKey: 'featured/1', postId: '3', postTitle: '并发控制' },
    { ...featured, eventKey: 'featured/2', objectKey: 'post/4' },
  ], unread: 2 })
  const view = await mountInbox()
  try {
    await vi.advanceTimersByTimeAsync(1)
    const [visible, hidden] = view.findAll('article')
    expect(visible.text()).toContain('帖子入选精选')
    expect(visible.get('a').attributes('href')).toBe('/posts/3')
    expect(hidden.find('a').exists()).toBe(false)
    expect(hidden.text()).toContain('原内容暂不可访问')
  } finally { view.unmount() }
})
it('returns to the first unread page when a write empties the last page',async()=>{
  request.mockResolvedValueOnce({items:[message],total:21,unread:21})
    .mockResolvedValueOnce({unread:20})
    .mockResolvedValueOnce({items:[],total:20,unread:20})
    .mockResolvedValueOnce({items:[{...message,message:'仍有未读'}],total:20,unread:20})
  const view=await mountInbox('/inbox?tab=unread&cursor=reply%2F2')
  try {
    await vi.advanceTimersByTimeAsync(1)
    await view.get('article .plain').trigger('click')
    await vi.advanceTimersByTimeAsync(1)
    expect(view.text()).toContain('仍有未读')
    expect(request.mock.calls[3][0]).toBe('/inbox?archived=false&unreadOnly=true')
  } finally {view.unmount()}
})
it('opens the report result directly instead of placing it below messages',async()=>{
  request.mockImplementation(async path => path==='/reports/4' ? {reportId:'4',status:'closed'} : {items:[message],unread:1})
  const view=await mountInbox('/inbox?report=4')
  try {
    await vi.advanceTimersByTimeAsync(1)
    expect(view.text()).toContain('#4 · 已结案')
    expect(view.find('article').exists()).toBe(false)
  } finally { view.unmount() }
})
