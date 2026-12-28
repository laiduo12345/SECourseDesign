// @vitest-environment jsdom
import { createPinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import IntakeAdminView from './IntakeAdminView.vue'
import { useSession } from '../session'

function openAdmin(roles: string[]) {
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
    candidateId: '3', title: '待裁定', reason: '发现相似原文', attribution: '来源作者', receiptIds: ['21'],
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

    await view.get('button[aria-label="裁定候选 #3"]').trigger('click')
    const decision = view.get('form[aria-labelledby=decision-heading]')
    await decision.get('select').setValue('link')
    await decision.trigger('submit')
    expect(decision.get('[role=alert]').text()).toContain('有效的原文编号')
    await decision.get('input').setValue('7')
    await decision.trigger('submit')
    expect(decision.get('[role=alert]').text()).toContain('请输入裁定理由')
    await decision.get('textarea').setValue('核对为同一原文')
    await decision.trigger('submit')
    await flushPromises()
    expect(requests.mock.calls.slice(-3).map(([url]) => url)).toEqual([
      '/api/v1/candidates/3/decision', '/api/v1/candidates?status=pending', '/api/v1/receipts/21',
    ])
    expect(view.text()).toContain('当前没有待审核候选')
    expect(view.get('[aria-labelledby=batch-results]').text()).toContain('已关联已有原文')
    expect(view.get('[aria-labelledby=decision-results]').text()).toContain('已关联已有原文')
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
      items: decided ? [] : [{ candidateId: '5', title: '待审核', reason: '需复核', matches: [] }],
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
    await view.get('button[aria-label="裁定候选 #5"]').trigger('click')
    const decision = view.get('form[aria-labelledby=decision-heading]')
    await decision.get('select').setValue(action)
    await decision.get('textarea').setValue('人工复核结果')
    await decision.trigger('submit')
    await flushPromises()
    const call = requests.mock.calls.find(([path]) => path === '/api/v1/candidates/5/decision')
    expect(call?.[0]).toBe('/api/v1/candidates/5/decision')
    expect(view.get('[aria-labelledby=decision-results]').text()).toContain(label)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
