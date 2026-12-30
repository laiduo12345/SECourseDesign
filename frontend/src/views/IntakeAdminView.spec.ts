// @vitest-environment jsdom
import { createPinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import IntakeAdminView from './IntakeAdminView.vue'
import { useSession } from '../session'

function openAdmin(roles: string[]) {
  HTMLDialogElement.prototype.showModal = function(){this.open=true}
  HTMLDialogElement.prototype.close = function(){this.open=false}
  const pinia = createPinia()
  const session = useSession(pinia)
  session.roles = roles
  return mount(IntakeAdminView, { global: { plugins: [pinia], stubs: { RouterLink: true } } })
}

it('does not request candidate or catalog data for a non-admin', async () => {
  const requests = vi.fn()
  vi.stubGlobal('fetch', requests)
  const view = openAdmin(['member', 'moderator'])
  try {
    await flushPromises()
    expect(view.get('[role=alert]').text()).toContain('仅管理员')
    expect(requests).not.toHaveBeenCalled()
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('imports a batch and reloads both candidate and receipt after a link decision', async () => {
  const pending = { receiptId: '21', outcome: 'pending', candidateId: '3' }
  const linked = { receiptId: '21', outcome: 'linked', postId: '8' }
  const candidate = {
    candidateId: '3', version: 1, status: 'pending', title: '待裁定', reason: '发现相似原文', attribution: '来源作者', receiptIds: ['21'],
    matches: [{ resourceId: '7', title: '相似原文', similarity: 0.9 }],
  }
  let decided = false
  const requests = vi.fn((url: string, options: RequestInit) => {
    let body: unknown
    if (url === '/api/v1/catalog') body = { boards: [{ id: '1', name: 'I1' }] }
    else if (url === '/api/v1/candidates?status=pending') body = { items: decided ? [] : [candidate] }
    else if (url === '/api/v1/seed-imports') body = { receipts: [pending] }
    else if (url === '/api/v1/candidates/3/decision') {
      expect(JSON.parse(String(options.body))).toEqual({ action: 'link', resourceId: '7', reason: '核对为同一原文' })
      decided = true
      body = linked
    } else if (url === '/api/v1/receipts/21') body = linked
    else throw new Error('Unexpected request ' + url)
    return Promise.resolve(new Response(JSON.stringify(body)))
  })
  vi.stubGlobal('fetch', requests)
  const view = openAdmin(['admin'])
  try {
    await flushPromises()
    expect(view.get('.candidate').text()).toContain('来源作者')
    await view.get('nav button:last-child').trigger('click')
    const batch = view.get('form')
    await batch.get('textarea').setValue('项目前期收录')
    await batch.get('input:not([type])').setValue('种子样本')
    await batch.get('input[type=url]').setValue('https://example.org/article')
    await batch.findAll('input')[2].setValue('样本来源')
    await batch.get('select').setValue('1')
    await batch.trigger('submit')
    await flushPromises()
    const seedOptions = requests.mock.calls.find(([path]) => path === '/api/v1/seed-imports')?.[1]
    expect(new Headers(seedOptions?.headers).get('Idempotency-Key')).toBeTruthy()
    expect(JSON.parse(String(seedOptions?.body))).toEqual({
      reason: '项目前期收录',
      items: [{ rowKey: '1', title: '种子样本', originalUrl: 'https://example.org/article', source: '样本来源', boardId: '1' }],
    })
    expect(view.get('[aria-labelledby=batch-results]').text()).toContain('待审核')

    await view.get('nav button:first-child').trigger('click')
    await view.get('#intake-decide-3').trigger('click')
    const decision = view.get('form[aria-labelledby=decision-heading]')
    await decision.get('select').setValue('link')
    await decision.trigger('submit')
    expect(decision.get('[role=alert]').text()).toContain('有效的原文编号')
    await decision.get('input').setValue('7')
    await decision.trigger('submit')
    expect(decision.get('[role=alert]').text()).toContain('请输入裁定理由')
    await decision.get('textarea').setValue('核对为同一原文')
    await decision.trigger('submit')
    expect(view.get('dialog').element.open).toBe(true)
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    expect(requests.mock.calls.slice(-3).map(([url]) => url)).toEqual([
      '/api/v1/candidates/3/decision', '/api/v1/candidates?status=pending', '/api/v1/receipts/21',
    ])
    expect(view.text()).toContain('当前没有待审核候选')
    expect(view.get('[aria-labelledby=decision-results]').text()).toContain('已关联已有原文')
    await view.get('nav button:last-child').trigger('click')
    expect(view.get('[aria-labelledby=batch-results]').text()).toContain('已关联已有原文')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it.each([
  { action: 'approve', outcome: 'published', label: '已发布' },
  { action: 'return', outcome: 'returned', label: '已退回' },
])('sends a $action decision with the reason and renders the receipt', async ({ action, outcome, label }) => {
  const answer = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body)))
  const receipt = { receiptId: '30', outcome, reason: '人工复核结果' }
  let decided = false
  const requests = vi.fn((path: string, options: RequestInit) => {
    if (path === '/api/v1/catalog') return answer({ boards: [] })
    if (path === '/api/v1/candidates?status=pending') return answer({
      items: decided ? [] : [{ candidateId: '5', version: 1, status: 'pending', title: '待审核', reason: '需复核', matches: [] }],
    })
    if (path === '/api/v1/candidates/5/decision') {
      expect(JSON.parse(String(options.body))).toEqual({ action, reason: '人工复核结果' })
      decided = true
      return answer(receipt)
    }
    if (path === '/api/v1/receipts/30') return answer(receipt)
    throw new Error('Unexpected request ' + path)
  })
  vi.stubGlobal('fetch', requests)
  const view = openAdmin(['admin'])
  try {
    await flushPromises()
    await view.get('#intake-decide-5').trigger('click')
    const decision = view.get('form[aria-labelledby=decision-heading]')
    await decision.get('select').setValue(action)
    await decision.get('textarea').setValue('人工复核结果')
    await decision.trigger('submit')
    expect(view.get('dialog').element.open).toBe(true)
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    const call = requests.mock.calls.find(([path]) => path === '/api/v1/candidates/5/decision')
    expect(call?.[0]).toBe('/api/v1/candidates/5/decision')
    expect(view.get('[aria-labelledby=decision-results]').text()).toContain(label)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

const sample = { candidateId: '3', version: 1, status: 'pending', title: '待审样本', reason: '相似标题', matches: [] }
const pending = { receiptId: '21', outcome: 'pending', candidateId: '3' }
const queuePath = '/api/v1/candidates?status=pending'
const refreshButton = '[aria-labelledby=queue-heading] .actions button'
const formSelector = 'form[aria-labelledby=decision-heading]'
const answer = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))

async function setupQueue(handler: (url: string, options: RequestInit) => Promise<Response>) {
  vi.stubGlobal('fetch', vi.fn((url: string, options: RequestInit) => {
    if (url === '/api/v1/catalog') return answer({ boards: [{ id: '1', name: '测试板块' }] })
    return handler(url, options)
  }))
  const view = openAdmin(['admin'])
  await flushPromises()
  return view
}

it('clears snapshots and an open decision on 403 even if an older import returns afterwards', async () => {
  let revoked = false
  let complete!: (response: Response) => void
  const slowImport = new Promise<Response>(resolve => { complete = resolve })
  const view = await setupQueue(url => {
    if (url === '/api/v1/session') return answer({ memberId: '1', roles: ['member'], csrfToken: 'new' })
    if (url === '/api/v1/seed-imports') return slowImport
    if (url === queuePath) return revoked ? answer({ code: 'FORBIDDEN', message: '已无权限' }, 403)
      : answer({ items: [sample] })
    throw new Error(url)
  })
  try {
    await view.get('#intake-decide-3').trigger('click')
    await view.get('nav button:last-child').trigger('click')
    await view.get('form').trigger('submit')
    await view.get('nav button:first-child').trigger('click')
    revoked = true
    await view.get(refreshButton).trigger('click')
    await flushPromises()
    complete(await answer({ receipts: [pending] }))
    await flushPromises()
    expect(view.get('[role=alert]').text()).toContain('仅管理员')
    expect(view.text()).not.toContain(sample.title)
    expect(view.find('form').exists()).toBe(false)
    expect(view.find('.receipt-summary').exists()).toBe(false)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('refreshes after import and ignores the pre-import response even when it arrives last', async () => {
  let complete!: (response: Response) => void
  const slowQueue = new Promise<Response>(resolve => { complete = resolve })
  let reads = 0
  const view = await setupQueue(url => {
    if (url === '/api/v1/seed-imports') return answer({ receipts: [pending] })
    if (url !== queuePath) throw new Error(url)
    reads++
    if (reads === 2) return slowQueue
    return answer({ items: reads === 1 ? [] : [sample] })
  })
  try {
    await view.get(refreshButton).trigger('click')
    await view.get('nav button:last-child').trigger('click')
    await view.get('form').trigger('submit')
    await flushPromises()
    complete(await answer({ items: [] }))
    await flushPromises()
    expect(reads).toBe(3)
    expect(view.get('[aria-labelledby=batch-results]').text()).toContain('待审核')
    await view.get('nav button:first-child').trigger('click')
    expect(view.get('.candidate').text()).toContain(sample.title)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('closes an unsent decision when another reviewer has resolved the candidate', async () => {
  let removed = false
  const view = await setupQueue(() => answer({ items: removed ? [] : [sample] }))
  try {
    await view.get('#intake-decide-3').trigger('click')
    expect(view.find(formSelector).exists()).toBe(true)
    removed = true
    await view.get(refreshButton).trigger('click')
    await flushPromises()
    expect(view.text()).toContain('已不在当前待审列表')
    expect(view.find(formSelector).exists()).toBe(false)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('retains only the original retry when a lost decision removes a candidate', async () => {
  const writes: RequestInit[] = []
  const result = { receiptId: '21', outcome: 'returned', reason: '资料不完整' }
  const view = await setupQueue(async (url, options) => {
    if (url === queuePath) return answer({ items: writes.length ? [] : [sample] })
    if (url === '/api/v1/receipts/21') return answer(result)
    if (url !== '/api/v1/candidates/3/decision') throw new Error(url)
    writes.push(options)
    if (writes.length === 1) throw new Error('response lost')
    return answer(result)
  })
  try {
    await view.get('#intake-decide-3').trigger('click')
    const form = view.get(formSelector)
    await form.get('select').setValue('return')
    await form.get('textarea').setValue(result.reason)
    await form.trigger('submit')
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    await view.get(refreshButton).trigger('click')
    await flushPromises()
    expect(form.get('select').element.disabled).toBe(true)
    expect(form.get('button[type=submit]').text()).toBe('重试裁定')
    await form.trigger('submit')
    await flushPromises()
    expect(writes).toHaveLength(2)
    expect(writes[1].body).toBe(writes[0].body)
    const key = (request: RequestInit) => new Headers(request.headers).get('Idempotency-Key')
    expect(key(writes[0])).toBeTruthy()
    expect(key(writes[1])).toBe(key(writes[0]))
    expect(view.get('[aria-labelledby=decision-results]').text()).toContain('已退回')
    expect(view.find(formSelector).exists()).toBe(false)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})


it('keeps candidate drafts separate and confirms the chosen match without writing on cancel',async()=>{
  const list = [
    {...sample,candidateId:'6',title:'候选甲',boardId:'1',originalUrl:'https://example.org/a',
      matches:[{resourceId:'12',title:'参考资料',similarity:0.87}]},
    {...sample,candidateId:'1',title:'候选乙',originalUrl:'javascript:alert(1)'},
  ]
  const handler=vi.fn(async()=>answer({items:list}))
  const view=await setupQueue(handler)
  try {
    await view.get('#intake-decide-6').trigger('click')
    expect(view.get<HTMLSelectElement>('.review select').element.value).toBe('')
    expect(view.get('.review').text()).toContain('测试板块')
    await view.get('.compare button').trigger('click')
    await view.get('.review textarea').setValue('依据甲')
    await view.get('#intake-decide-1').trigger('click')
    expect(view.get<HTMLTextAreaElement>('.review textarea').element.value).toBe('')
    expect(view.find('.review a').exists()).toBe(false)
    await view.get('#intake-decide-6').trigger('click')
    await view.get('.review').trigger('submit')
    expect(view.get('dialog').text()).toContain('候选 #6 · 候选甲')
    expect(view.get('dialog').text()).toContain('关联原文 #12')
    expect(view.get('dialog').text()).toContain('依据甲')
    await view.get('dialog [autofocus]').trigger('click')
    expect(handler).toHaveBeenCalledOnce()
  } finally {view.unmount(); vi.unstubAllGlobals()}
})

it('refreshes the active cursor and retains reasons when moving through the queue',async()=>{
  const handler=vi.fn(async (path:string)=>path===queuePath
    ? answer({items:[sample],nextCursor:'3'})
    : answer({items:[{...sample,candidateId:'2',title:'下一页候选'}]}))
  const view=await setupQueue(handler)
  try {
    await view.get('.review textarea').setValue('第一条的理由')
    await view.get('.pages button').trigger('click')
    await flushPromises()
    expect(view.get('#decision-heading').text()).toBe('下一页候选')
    await view.get('.review select').setValue('return')
    await view.get('.review textarea').setValue('第二条的理由')
    await view.get(refreshButton).trigger('click')
    await flushPromises()
    expect(handler.mock.calls.at(-1)?.[0]).toBe(queuePath+'&cursor=3')
    expect(view.get<HTMLTextAreaElement>('.review textarea').element.value).toBe('第二条的理由')
    expect(view.get<HTMLSelectElement>('.review select').element.value).toBe('return')
    await view.get('.pages button').trigger('click')
    await flushPromises()
    expect(view.get<HTMLTextAreaElement>('.review textarea').element.value).toBe('第一条的理由')
  } finally {view.unmount();vi.unstubAllGlobals()}
})

it('keeps an unconfirmed desktop decision visible if the viewport narrows',async()=>{
  const view=await setupQueue(async path=>{
    if (path===queuePath) return answer({items:[sample]})
    throw new Error('offline')
  })
  try {
    // Desktop renders the first detail without an explicit selection.
    await view.get('.review select').setValue('return')
    await view.get('.review textarea').setValue('需补充资料')
    await view.get(formSelector).trigger('submit')
    await view.get('dialog .primary').trigger('click')
    await flushPromises()
    expect(view.get('.workspace').classes()).toContain('opened')
    expect(view.get('.review [type=submit]').text()).toBe('重试裁定')
  } finally {view.unmount();vi.unstubAllGlobals()}
})
