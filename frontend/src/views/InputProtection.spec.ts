// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, it, vi, expect } from 'vitest'
import { useSession } from '../session'
import DraftView from './DraftView.vue'
import PostDetailView from './PostDetailView.vue'

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status })
const catalog = {boards:[], tags:[], sources:[]}
async function setup(path = '/submit') {
  const router = createRouter({history:createMemoryHistory(),routes:[
    {path:'/',component:{template:'<main>首页</main>'}},
    {path:'/submit',component:DraftView},
    {path:'/drafts',component:{template:'<div/>'}},
    {path:'/receipts',component:{template:'<div/>'}},
    {path:'/posts/:postId',component:PostDetailView},
    {path:'/members/:memberId',name:'member',component:{template:'<div/>'}},
  ]})
  const pinia = createPinia()
  useSession(pinia).memberId='2'
  await router.push(path)
  const wrapper = mount(RouterView,{global:{plugins:[pinia,router],stubs:{PostSidebar:true,ReportForm:true}}})
  await flushPromises()
  return {wrapper,router}
}
afterEach(() => { vi.unstubAllGlobals() })

it('blocks accidental loss, can cancel, retains failed writes and leaves only after a confirmed save', async () => {
  HTMLDialogElement.prototype.showModal = function () { this.open=true }
  HTMLDialogElement.prototype.close = function () { this.open=false }
  const request = vi.fn().mockResolvedValueOnce(response(catalog))
    .mockResolvedValueOnce(response({message:'保存失败'},422)).mockResolvedValueOnce(response({draftId:'12',version:1}))
  vi.stubGlobal('fetch',request)
  const {wrapper,router} = await setup()
  try {
    await wrapper.get('textarea').setValue('未保存正文')
    expect(window.dispatchEvent(new Event('beforeunload',{cancelable:true}))).toBe(false)
    const leave = async (selector:string) => {
      const navigation=router.push('/')
      await flushPromises()
      expect(wrapper.get('dialog').element.open).toBe(true)
      await wrapper.get(selector).trigger('click')
      await navigation
    }
    await leave('dialog [autofocus]')
    expect(request).toHaveBeenCalledTimes(1)
    await leave('dialog .primary')
    expect(wrapper.get('textarea').element.value).toBe('未保存正文')
    await leave('dialog .primary')
    expect(router.currentRoute.value.path).toBe('/')
    expect(window.dispatchEvent(new Event('beforeunload',{cancelable:true}))).toBe(true)
  } finally { wrapper.unmount() }
})

it('explains that a public summary is not saved and keeps it in the editor', async () => {
  HTMLDialogElement.prototype.showModal = function () { this.open=true }
  HTMLDialogElement.prototype.close = function () { this.open=false }
  const request = vi.fn().mockResolvedValueOnce(response(catalog))
    .mockResolvedValueOnce(response({draftId:'12',version:1}))
  vi.stubGlobal('fetch',request)
  const {wrapper,router} = await setup()
  try {
    await wrapper.get('select').setValue('external')
    await wrapper.get('[id$="-summary"]').setValue('只在推荐时提交')
    const leaving = router.push('/')
    await flushPromises()
    expect(wrapper.get('dialog .primary').text()).toBe('保存当前草稿')
    await wrapper.get('dialog .primary').trigger('click')
    await leaving
    expect(router.currentRoute.value.path).toBe('/submit')
    expect(wrapper.get<HTMLTextAreaElement>('[id$="-summary"]').element.value).toBe('只在推荐时提交')
    expect(request.mock.calls[1][1].body).not.toContain('只在推荐时提交')
  } finally { wrapper.unmount() }
})

it('restores inputs across a visibility recheck but never transfers them to a different post',async()=>{
  vi.spyOn(document,'hidden','get').mockReturnValue(false)
  vi.stubGlobal('fetch',async (url:string) => {
    if(url.endsWith('/catalog')) return response(catalog)
    if(url.split('?')[0].endsWith('comments')) return response({items:[{commentId:'1',body:'你好',authorId:'3'}], total:1})
    if(url.split('?')[0].endsWith('answers')) return response({items:[], total:0})
    return response({version:1,summary:{id:url.split('/').at(-1),title:'Q',kind:'question',tags:[],boardId:'1',publishedAt:'2026-01-01'}})
  })
  const {wrapper,router}=await setup('/posts/1')
  try {
    await wrapper.get<HTMLTextAreaElement>('#answers textarea').setValue('答案')
    await wrapper.get<HTMLTextAreaElement>('#comments > form textarea').setValue('主评论')
    await wrapper.get('#reply-button-1').trigger('click')
    await wrapper.get<HTMLTextAreaElement>('#reply-text-1').setValue('回复')
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(wrapper.get<HTMLTextAreaElement>('#answers textarea').element.value).toBe('答案')
    expect(wrapper.get<HTMLTextAreaElement>('#comments > form textarea').element.value).toBe('主评论')
    expect(wrapper.get<HTMLTextAreaElement>('#reply-text-1').element.value).toBe('回复')
    await router.push('/posts/2')
    await flushPromises()
    expect(wrapper.get<HTMLTextAreaElement>('#answers textarea').element.value).toBe('')
    expect(wrapper.find('#reply-text-1').exists()).toBe(false)
  } finally { wrapper.unmount(); vi.restoreAllMocks() }
})
