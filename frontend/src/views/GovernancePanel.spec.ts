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
