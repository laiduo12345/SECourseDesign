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
async function show(role='admin') {
  const pinia = createPinia()
  const session = useSession(pinia)
  session.memberId='4'
  session.roles=[role]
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

it('limits board moderators to board actions and isolates the manual target type',async()=>{
  const {view}=await show('moderator')
  try {
    await view.get('nav button:last-child').trigger('click')
    const available=view.findAll('option').map(item=>item.element.value)
    expect(available).toEqual(expect.arrayContaining(['pin','unpin','lock','unlock','nominate','restore']))
    for(const action of ['withdraw','delete','feature']) expect(available).not.toContain(action)
    await view.get('select').setValue('hide_comment')
    await view.get('input').setValue('42')
    await view.get('textarea').setValue('无关推广')
    await view.get('form').trigger('submit')
    expect(view.get('dialog').text()).toContain('回复 #42')
    fetcher.mockResolvedValueOnce(response({decisionId:'19',reason:'无关推广'}))
    await view.get('dialog .danger').trigger('click')
    await flushPromises()
    const [url,init]=fetcher.mock.calls[1]
    expect(url).toContain('/moderation-decisions')
    expect(JSON.parse(init.body)).toEqual({commentId:'42',action:'hide_comment',reason:'无关推广'})
    expect(view.get('[role=status]').text()).toContain('#19')
  } finally {view.unmount()}
})

it.each(['lock','unlock','pin','unpin','nominate','withdraw','delete','feature','restore'])(
  'confirms the exact manual %s request', async action=>{
    const {view}=await show()
    try {
      await view.get('nav button:last-child').trigger('click')
      await view.get('select').setValue(action)
      await view.get('input').setValue('51')
      await view.get('textarea').setValue(' 核实依据 ')
      await view.get('form').trigger('submit')
      expect(fetcher).toHaveBeenCalledOnce()
      const dialog=view.get('dialog')
      expect(dialog.text()).toContain(action==='restore'?'决定 #51':'帖子 #51')
      if(action==='feature') expect(dialog.text()).toContain('公开')
      if(action==='delete') expect(dialog.text()).toContain('不能通过版务恢复')
      fetcher.mockResolvedValueOnce(response({decisionId:'28',reason:'核实依据'}))
      await dialog.get('button:last-child').trigger('click')
      await flushPromises()
      const [url,init]=fetcher.mock.calls[1]
      expect(url).toBe('/api/v1/moderation-decisions'+(action==='restore'?'/51/restoration':''))
      expect(JSON.parse(init.body)).toEqual(action==='restore'
        ? {reason:'核实依据'} : {reason:'核实依据',action,postId:'51'})
      expect(view.get('input').element.value).toBe('')
    } finally {view.unmount()}
  },
)

it('requires current admin privileges to close a transferred case even for its handler',async()=>{
  const items = [true,false].map((takenOver,i)=>({
    ...cases[i],report:{reportId:String(i+1),status:'verifying',handlerId:'4',takenOver},
  }))
  fetcher.mockResolvedValueOnce(response({items}))
  const {view}=await show('moderator')
  try {
    expect(view.get('article').text()).toContain('仍有管理员权限')
    expect(view.find('article textarea').exists()).toBe(false)
    await view.get('#case-2').trigger('click')
    expect(view.find('article textarea').exists()).toBe(true)
  } finally {view.unmount()}
})

it('only offers closure on unclaimed cases or those assigned to this reviewer',async()=>{
  const items=['escalated','verifying','verifying'].map((status,i)=>({
    ...cases[0],target:{postId:'8',category:'广告',description:'核实'},
    report:{reportId:String(i+1),status,handlerId:[undefined,'7','4'][i],takenOver:i===2},
  }))
  fetcher.mockResolvedValueOnce(response({items}))
  const {view}=await show()
  try {
    expect(view.get('article').text()).toContain('等待管理员接手')
    expect(view.find('article textarea').exists()).toBe(false)
    await view.get('#case-2').trigger('click')
    expect(view.get('article').text()).toContain('经办人 #7')
    expect(view.find('article textarea').exists()).toBe(false)
    await view.get('#case-3').trigger('click')
    await view.get('textarea').setValue('核实')
    await view.findAll('article button').find(button=>button.text()==='下架并结案')!.trigger('click')
    expect(view.get('dialog').text()).toContain('案件 #3')
    fetcher.mockResolvedValueOnce(response({decisionId:'90',reason:'核实'}))
      .mockResolvedValueOnce(response({items:[]}))
    await view.get('dialog .danger').trigger('click')
    await flushPromises()
    expect(fetcher.mock.calls[1][0]).toContain('/reports/3/closure')
    expect(JSON.parse(fetcher.mock.calls[1][1].body)).toEqual({action:'withdraw',reason:'核实'})
  } finally {view.unmount()}
})

function queue(status:string, handlerId?:string, takenOver?:boolean) {
  return response({items:[{...cases[0],report:{reportId:'1',status,handlerId,takenOver}}]})
}

it('confirms takeover once, then refreshes both handler labels', async()=>{
  fetcher.mockResolvedValueOnce(queue('escalated'))
  const {view}=await show()
  try {
    await view.get('.handling button').trigger('click')
    expect(view.get('.handling section').text()).toContain('证据1')
    await view.get('.handling section button').trigger('click')
    expect(fetcher).toHaveBeenCalledOnce()
    await view.get('.handling button').trigger('click')
    fetcher.mockResolvedValueOnce(response({reportId:'1',status:'verifying'}))
      .mockResolvedValueOnce(queue('verifying','4',true))
    const submit=view.get('.handling .primary')
    await Promise.all([submit.trigger('click'),submit.trigger('click')])
    await flushPromises()
    expect(fetcher).toHaveBeenCalledTimes(3)
    const [url,options]=fetcher.mock.calls[1]
    expect(url).toBe('/api/v1/reports/1/handling')
    expect(options.method).toBe('PUT')
    expect(JSON.parse(options.body)).toEqual({action:'take_over'})
    for(const selector of ['#case-1','article']) expect(view.get(selector).text()).toContain('经办人 #4')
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
    await view.get('article .handling button').trigger('click')
    fetcher.mockRejectedValueOnce(new Error('offline'))
    await view.get('article .handling .primary').trigger('click')
    await flushPromises()
    expect(view.get('textarea').element.value).toBe('保留核实依据')
    expect(view.get('article .handling [role=alert]').text()).toContain('无法连接')
    fetcher.mockResolvedValueOnce(new Response('{}',{status:409}))
      .mockResolvedValueOnce(queue('verifying','45'))
    await view.get('article .handling .primary').trigger('click')
    await flushPromises()
    expect(view.get('#case-1').text()).toContain('经办人 #45')
    expect(view.find('article .handling').exists()).toBe(false)
    expect(view.find('article .danger').exists()).toBe(false)
    const writes=fetcher.mock.calls.filter(([url])=>url.endsWith('/handling'))
    expect(JSON.parse(writes[0][1].body)).toEqual({action:'verify'})
    expect(writes[1][1].headers.get('Idempotency-Key')).toBe(writes[0][1].headers.get('Idempotency-Key'))
  } finally {view.unmount()}
})

it('uses the scoped queue for verification and escalation without extra permission fields',async()=>{
  const {view}=await show('moderator')
  try {
    const actions=()=>view.findAll('article .handling button').map(b=>b.text())
    expect(actions()).toEqual(['开始核实','移交管理员'])
    await view.get('textarea').setValue('保留本案输入')
    for (const [action,status,handler] of [['verify','verifying','4'],['escalate','escalated',undefined]] as const) {
      await view.get('article .handling button').trigger('click')
      fetcher.mockResolvedValueOnce(response({reportId:'1',status,handlerId:handler}))
        .mockResolvedValueOnce(queue(status,handler))
      await view.get('article .handling .primary').trigger('click')
      await flushPromises()
      expect(JSON.parse(fetcher.mock.calls.at(-2)![1].body)).toEqual({action})
      if (handler) {
        expect(actions()).toEqual(['移交管理员'])
        expect(view.get('textarea').element.value).toBe('保留本案输入')
      }
    }
    expect(actions()).toEqual([])
    expect(view.find('article textarea').exists()).toBe(false)
    for (const selector of ['#case-1','article']) expect(view.get(selector).text()).toContain('待管理员接手')
  } finally {view.unmount()}
})

it('forwards a known out-of-scope ID without loading its evidence or offering closure',async()=>{
  fetcher.mockResolvedValueOnce(response({items:[]}))
  const {view,session}=await show('moderator')
  try {
    expect(view.find('article').exists()).toBe(false)
    const field = 'details input'
    await view.get(field).setValue('0')
    expect(view.get('details button').attributes('disabled')).toBeDefined()
    await view.get(field).setValue('52')
    await view.get('details form').trigger('submit')
    expect(view.get('details section').text()).toContain('案件 #52')
    await view.get('details section button').trigger('click')
    expect(fetcher).toHaveBeenCalledOnce()
    expect(view.get<HTMLInputElement>(field).element.value).toBe('52')
    for (const status of [409,200]) {
      await view.get('details form').trigger('submit')
      fetcher.mockResolvedValueOnce(new Response('{}',{status})).mockResolvedValueOnce(response({items:[]}))
      await view.get('details .primary').trigger('click')
      await flushPromises()
      const [path,options]=fetcher.mock.calls.at(-2)!
      expect(path).toBe('/api/v1/reports/52/handling')
      expect(options.method).toBe('PUT')
      expect(JSON.parse(options.body)).toEqual({action:'escalate'})
      expect(fetcher.mock.calls.at(-1)![0]).toBe('/api/v1/reports?closed=false')
      expect(view.get<HTMLInputElement>(field).element.value).toBe(status===409?'52':'')
    }
    expect(fetcher).toHaveBeenCalledTimes(5)
    session.roles=['member']
    await flushPromises()
    expect(view.find('.handling').exists()).toBe(false)
  } finally {view.unmount()}
})

it('never offers a second takeover or handling on a closed case',async()=>{
  fetcher.mockResolvedValueOnce(queue('verifying','4',true))
  const {view}=await show()
  try {
    expect(view.find('.handling').exists()).toBe(false)
    expect(view.find('article textarea').exists()).toBe(true)
    fetcher.mockResolvedValueOnce(queue('closed','4'))
    await view.get('nav button:nth-child(2)').trigger('click')
    await flushPromises()
    expect(view.find('.handling').exists()).toBe(false)
    expect(view.find('article textarea').exists()).toBe(false)
  } finally {view.unmount()}
})
