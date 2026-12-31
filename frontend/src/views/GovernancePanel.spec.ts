// @vitest-environment jsdom
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { useSession } from '../session'
import { setCsrfToken } from '../api/client'
import GovernancePanel from './GovernancePanel.vue'

const cases = ['1','2'].map(id=>({
  target:{commentId:id,category:'广告',description:'举报说明'+id},
  report:{reportId:id,status:'accepted'},evidence:'证据'+id,priority:0,
}))
const fetcher = vi.fn()
function response(data:unknown) { return new Response(JSON.stringify(data)) }
beforeEach(()=>{
  setCsrfToken('ok')
  HTMLDialogElement.prototype.showModal = function(){ this.open=true }
  HTMLDialogElement.prototype.close = function(){ this.open=false }
  vi.stubGlobal('fetch',fetcher)
  fetcher.mockReset().mockImplementation(async()=>response({items:cases,pendingCount:2,closedCount:0}))
})
afterEach(()=>{ vi.unstubAllGlobals() })
async function show() {
  const pinia = createPinia()
  const session = useSession(pinia)
  session.roles=['admin']
  const view = mount(GovernancePanel,{global:{plugins:[pinia],stubs:{RouterLink:true}}})
  await flushPromises()
  return {view,session}
}

it('keeps reasons per case and retries the confirmed intent with the original key', async()=>{
  const {view}=await show()
  try {
    expect(fetcher.mock.calls[0][0]).toContain('closed=false')
    await view.get('textarea').setValue('理由甲')
    await view.get('#case-2').trigger('click')
    expect(view.get('textarea').element.value).toBe('')
    await view.get('textarea').setValue('理由乙')
    await view.get('#case-1').trigger('click')
    expect(view.get('textarea').element.value).toBe('理由甲')
    await view.get('article .danger').trigger('click')
    expect(view.get('dialog').text()).toContain('案件 #1 · 回复 #1')
    await view.get('dialog [autofocus]').trigger('click')
    expect(fetcher).toHaveBeenCalledOnce()
    await view.get('article .danger').trigger('click')
    fetcher.mockRejectedValueOnce(new Error('offline'))
    await view.get('dialog .danger').trigger('click')
    await flushPromises()
    expect(view.get('dialog [role=alert]').text()).toContain('无法连接')
    fetcher.mockResolvedValueOnce(response({decisionId:'8',reason:'理由甲'}))
      .mockResolvedValueOnce(response({items:cases.slice(1)}))
    await view.get('dialog .danger').trigger('click')
    await flushPromises()
    const [,first,second]=fetcher.mock.calls
    expect(first[0]).toContain('/reports/1/closure')
    expect(first[1].headers.get('Idempotency-Key')).toBe(second[1].headers.get('Idempotency-Key'))
    expect(JSON.parse(second[1].body)).toEqual({action:'hide_comment',reason:'理由甲'})
    expect(view.get('textarea').element.value).toBe('理由乙')
  } finally {view.unmount()}
})
it('does not retain evidence or a confirmation after a scope change', async()=>{
  const {view,session}=await show()
  try {
    await view.get('textarea').setValue('证据复核')
    await view.get('article .danger').trigger('click')
    session.roles=[]
    await flushPromises()
    expect(view.get('dialog').element.open).toBe(false)
    expect(view.text()).not.toContain('证据')
    expect(fetcher).toHaveBeenCalledOnce()
  } finally {view.unmount()}
})
it('isolates direct moderation from the case list and requires confirmation', async()=>{
  const {view}=await show()
  try {
    await view.get('nav button:last-child').trigger('click')
    await view.get('input').setValue('19')
    await view.get('textarea').setValue('复核')
    await view.get('form').trigger('submit')
    expect(view.get('dialog').text()).toContain('帖子 #19')
    expect(fetcher).toHaveBeenCalledOnce()
    await view.get('dialog [autofocus]').trigger('click')
    await view.get('input').setValue('20')
    expect(view.get('textarea').element.value).toBe('')
  } finally {view.unmount()}
})

it('refreshes after a competing closure without retrying the stale proposal', async()=>{
  const {view}=await show()
  try {
    await view.get('textarea').setValue('只用于案件一')
    await view.get('article .danger').trigger('click')
    fetcher.mockResolvedValueOnce(new Response(JSON.stringify({message:'状态已变化'}),{status:409}))
      .mockResolvedValueOnce(response({items:cases.slice(1),pendingCount:1,closedCount:1}))
    await view.get('dialog .danger').trigger('click')
    await flushPromises()
    expect(view.get('dialog').element.open).toBe(false)
    expect(view.get('[role=alert]').text()).toContain('案件 #1')
    expect(view.find('#case-1').exists()).toBe(false)
    expect(view.get('textarea').element.value).toBe('')
    expect(fetcher.mock.calls.filter(([,init])=>init.method==='POST')).toHaveLength(1)
  } finally {view.unmount()}
})

it('does not lose an unconfirmed receipt when another case is inspected',async()=>{
  const {view}=await show()
  try {
    for(const id of ['1','2','1']){
      await view.get('#case-'+id).trigger('click')
      await view.get('textarea').setValue('理由'+id)
      await view.get('article .danger').trigger('click')
      fetcher.mockRejectedValueOnce(new Error('lost'))
      await view.get('dialog .danger').trigger('click')
      await flushPromises()
      await view.get('dialog [autofocus]').trigger('click')
    }
    const keys=fetcher.mock.calls.slice(1).map(([,init])=>init.headers.get('Idempotency-Key'))
    expect(keys[0]).toBeTruthy()
    expect(keys[0]).toBe(keys[2])
    expect(keys[0]).not.toBe(keys[1])
  } finally {view.unmount()}
})

function queue(status:string, handlerId?:string, allowedActions?:string[]) {
  return response({items:[{...cases[0],boardId:'7',report:{reportId:'1',status,handlerId,allowedActions}}]})
}

it('confirms takeover once, then refreshes both handler labels', async()=>{
  fetcher.mockResolvedValueOnce(queue('escalated','18'))
  const {view,session}=await show()
  session.memberId='9'
  try {
    await view.get('.handling button').trigger('click')
    expect(view.get('.handling section').text()).toContain('证据1')
    await view.get('.handling section button').trigger('click')
    expect(fetcher).toHaveBeenCalledOnce()
    await view.get('.handling button').trigger('click')
    fetcher.mockResolvedValueOnce(response({reportId:'1',status:'verifying'}))
      .mockResolvedValueOnce(queue('verifying','9'))
    const submit=view.get('.handling .primary')
    await Promise.all([submit.trigger('click'),submit.trigger('click')])
    await flushPromises()
    expect(fetcher).toHaveBeenCalledTimes(3)
    const [url,options]=fetcher.mock.calls[1]
    expect(url).toBe('/api/v1/reports/1/handling')
    expect(options.method).toBe('PUT')
    expect(JSON.parse(options.body)).toEqual({action:'take_over'})
    for(const selector of ['#case-1','article']) expect(view.get(selector).text()).toContain('经办人 #9')
    expect(view.find('.handling').exists()).toBe(false)
  } finally {view.unmount()}
})

it('restricts out-of-board moderators to explicitly granted escalation',async()=>{
  const {view,session}=await show()
  try {
    fetcher.mockResolvedValueOnce(queue('accepted',undefined,['escalate']))
    session.roles=['moderator']
    session.grantedBoards=['3']
    await flushPromises()
    expect(view.get('.handling').text()).toBe('移交管理员')
    expect(view.find('article .danger').exists()).toBe(false)
    await view.get('.handling button').trigger('click')
    fetcher.mockResolvedValueOnce(response({reportId:'1',status:'escalated'}))
      .mockResolvedValueOnce(queue('escalated'))
    await view.get('.handling .primary').trigger('click')
    await flushPromises()
    expect(JSON.parse(fetcher.mock.calls.at(-2)![1].body)).toEqual({action:'escalate'})
    expect(view.find('.handling').exists()).toBe(false)
  } finally {view.unmount()}
})

it('preserves a draft on network failure and retires stale actions on conflict',async()=>{
  const {view,session}=await show()
  try {
    fetcher.mockResolvedValueOnce(queue('accepted'))
    session.roles=['moderator']
    session.grantedBoards=['7']
    await flushPromises()
    await view.get('textarea').setValue('保留核实依据')
    await view.get('.handling button').trigger('click')
    fetcher.mockRejectedValueOnce(new Error('offline'))
    await view.get('.handling .primary').trigger('click')
    await flushPromises()
    expect(view.get('textarea').element.value).toBe('保留核实依据')
    expect(view.get('.handling [role=alert]').text()).toContain('无法连接')
    fetcher.mockResolvedValueOnce(new Response('{}',{status:409}))
      .mockResolvedValueOnce(queue('verifying','45'))
    await view.get('.handling .primary').trigger('click')
    await flushPromises()
    expect(view.get('#case-1').text()).toContain('经办人 #45')
    expect(view.find('.handling').exists()).toBe(false)
    expect(view.find('article .danger').exists()).toBe(false)
    const writes=fetcher.mock.calls.filter(([url])=>url.endsWith('/handling'))
    expect(JSON.parse(writes[0][1].body)).toEqual({action:'verify'})
    expect(writes[1][1].headers.get('Idempotency-Key')).toBe(writes[0][1].headers.get('Idempotency-Key'))
  } finally {view.unmount()}
})

it('does not offer unsupported handling on the legacy queue, but preserves closure', async()=>{
  const {view}=await show()
  try {
    expect(view.find('.handling').exists()).toBe(false)
    expect(view.find('article .danger').exists()).toBe(true)
  } finally { view.unmount() }
})

it('does not let an escalation-only assignment without a board close the case',async()=>{
  const {view,session}=await show()
  try {
    fetcher.mockResolvedValueOnce(response({items:[{...cases[0],report:{
      ...cases[0].report,allowedActions:['escalate']
    }}]}))
    session.roles=['moderator']
    await flushPromises()
    expect(view.get('.handling').text()).toBe('移交管理员')
    expect(view.find('article .danger').exists()).toBe(false)
    session.roles=['member']
    await flushPromises()
    expect(view.find('.handling').exists()).toBe(false)
    expect(view.find('article').exists()).toBe(false)
  } finally {view.unmount()}
})
