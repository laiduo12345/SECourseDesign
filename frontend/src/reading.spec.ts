// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import PostsView from './views/PostsView.vue'
import PostDetailView from './views/PostDetailView.vue'
import MarkdownBody from './components/MarkdownBody.vue'
import { position } from './posts'

const item = (id:string) => ({id,kind:'article',title:'标题'+id,tags:[],boardId:'1',publishedAt:'2026-01-01T00:00:00Z'})
const response = (body:unknown, status = 200) => ({ok:status===200,status,json:async()=>body})
const page = (id:string, total = 1) => response({items:[item(id)],total})
function deferred() {
  let resolve!: (data: unknown) => void
  const promise = new Promise(r => { resolve = r })
  return {promise,resolve}
}

async function setup(request: ReturnType<typeof vi.fn>, path='/', boards: {id:string;name:string}[]=[]) {
  vi.stubGlobal('fetch',(url:string) => url.endsWith('/catalog') ? Promise.resolve(response({boards,tags:[],sources:[]})) : request(url))
  const router = createRouter({ history:createMemoryHistory(),routes:[
    {path:'/',name:'home',component:PostsView},
    {path:'/posts/:postId',name:'post',component:PostDetailView},
  ]})
  await router.push(path)
  const wrapper = mount(RouterView,{global:{plugins:[createPinia(),router],stubs:{Discussion:true,PostSidebar:true}}})
  await flushPromises()
  return {wrapper,router}
}
afterEach(() => {vi.unstubAllGlobals();position.url=''})

it('requests a page once and discards its result after a search', async () => {
  const slow = deferred()
  const request = vi.fn().mockResolvedValueOnce(page('1',40)).mockReturnValueOnce(slow.promise).mockResolvedValueOnce(page('3'))
  const {wrapper} = await setup(request)
  const more = wrapper.get('[aria-label="下一页"]')
  await Promise.all([more.trigger('click'),more.trigger('click')])
  await flushPromises()
  expect(request.mock.calls.filter(([path])=>path.includes('page=2'))).toHaveLength(1)
  await wrapper.get('input[type=search]').setValue('new')
  await wrapper.get('form.search').trigger('submit')
  await flushPromises()
  expect(request.mock.lastCall?.[0]).toContain('q=new')
  expect(request.mock.lastCall?.[0]).toContain('page=1')
  expect(request.mock.lastCall?.[0]).not.toContain('cursor')
  slow.resolve(page('2'))
  await flushPromises()
  expect(wrapper.findAll('li h2').map(x=>x.text())).toEqual(['标题3'])
  wrapper.unmount()
})

it('uses a changed filter from the first page, retries an error and shows empty results',async()=>{
  const request=vi.fn().mockResolvedValueOnce(page('1',40)).mockRejectedValueOnce(new Error()).mockResolvedValueOnce(response({items:[]}))
  const {wrapper}=await setup(request)
  await wrapper.get('input[type=search]').setValue('postgres')
  expect(wrapper.get('.message').text()).not.toContain('下一页')
  await wrapper.get('.message button').trigger('click')
  await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toContain('重试')
  await wrapper.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.message').text()).toContain('没有找到')
  expect(request.mock.calls.every(([url])=>!url.includes('cursor='))).toBe(true)
  wrapper.unmount()
})

it('rechecks the new post on a reused route and clears the old content before a 404',async()=>{
  const slow=deferred()
  const request=vi.fn().mockResolvedValueOnce(response({summary:item('1'),version:1,bodyMarkdown:'正文'})).mockReturnValueOnce(slow.promise)
  const {wrapper,router}=await setup(request,'/posts/1')
  expect(wrapper.text()).toContain('标题1')
  await router.push('/posts/2')
  await flushPromises()
  expect(wrapper.text()).not.toContain('正文')
  expect(request).toHaveBeenLastCalledWith('/api/v1/posts/2')
  slow.resolve(response({message:'gone'},404))
  await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toContain('不可用')
  expect(wrapper.text()).not.toContain('标题1')
  wrapper.unmount()
})

it('renders code but excludes raw HTML, images and unsafe link protocols',()=>{
  const wrapper=mount(MarkdownBody,{props:{source:'<script>alert(1)</script>\n\n<img src=x> [bad](javascript:alert(1)) [good](https://example.org)\n\n```js\nx < y\n```'}})
  expect(wrapper.find('script,img').exists()).toBe(false)
  expect(wrapper.findAll('a')).toHaveLength(1)
  expect(wrapper.get('a').attributes('href')).toBe('https://example.org')
  expect(wrapper.get('pre code').text()).toContain('x < y')
})

it('uses pinned ordering when browsing a board and keeps other feeds independent',async()=>{
  const request = vi.fn().mockResolvedValue(page('1',40))
  const {wrapper,router} = await setup(request,'/',[{id:'1',name:'开发'}])
  const params = () => new URL(request.mock.lastCall?.[0],'https://forum.test').searchParams
  const click = async (selector:string) => {
    await wrapper.get(selector).trigger('click')
    await flushPromises()
  }
  try {
    await click('.sidebar .board')
    expect(router.currentRoute.value.query).toMatchObject({entry:'board',boardId:'1'})
    expect(params().get('entry')).toBe('board')
    await click('[aria-label="下一页"]')
    expect(Object.fromEntries(params())).toMatchObject({entry:'board',boardId:'1',page:'2'})
    await click('.sidebar .board')
    expect(params().get('entry')).toBe('latest')
    expect(params().has('boardId')).toBe(false)
    await router.push('/?entry=latest&boardId=1')
    await flushPromises()
    expect(params().get('entry')).toBe('board')
    await wrapper.findAll('.tabs button').find(b=>b.text()==='精选')!.trigger('click')
    await flushPromises()
    expect(Object.fromEntries(params())).toMatchObject({entry:'featured',boardId:'1',sort:'rank'})
  } finally {wrapper.unmount()}
})

it('uses ranking only on the featured list and clears incompatible filters when changing tabs', async () => {
  const request = vi.fn().mockResolvedValue(page('1',40))
  const { wrapper,router } = await setup(request,'/?tag=SQL&source=test&kind=external')
  const select = async (name:string) => {
    await wrapper.findAll('.tabs button').find(b => b.text() === name)!.trigger('click')
    await flushPromises()
  }
  expect(wrapper.get('.tabs').text()).not.toContain('关注')
  await select('精选')
  expect(router.currentRoute.value.query).toEqual({entry:'featured',sort:'rank',tag:'SQL'})
  await select('问答')
  expect(router.currentRoute.value.query).toEqual({entry:'questions',sort:'latest',tag:'SQL'})
  await wrapper.get('.chips button').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({entry:'questions',sort:'latest'})
  await select('外链')
  expect(router.currentRoute.value.query).toEqual({entry:'latest',sort:'latest',kind:'external'})
  expect(request.mock.calls.every(([url]) => !url.includes('cursor='))).toBe(true)
  wrapper.unmount()
})

it('uses the clamped response once and keeps subsequent navigation live', async () => {
  const request = vi.fn().mockResolvedValueOnce(page('42',41)).mockResolvedValueOnce(page('2',41))
  const { wrapper,router } = await setup(request,'/?page=900&limit=20&tag=SQL')
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(1)
  expect(router.currentRoute.value.query).toMatchObject({page:'3',limit:'20',tag:'SQL'})
  expect(wrapper.get('li h2').text()).toBe('标题42')
  expect(wrapper.get('.pager [aria-current]').text()).toBe('3')
  await wrapper.get('[aria-label="上一页"]').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(2)
  expect(request.mock.lastCall?.[0]).toContain('page=2&limit=20')
  wrapper.unmount()
})

it('uses the library API entry and leaves no invented votes or page totals', async () => {
  const request = vi.fn().mockResolvedValue(page('1',40))
  const { wrapper } = await setup(request,'/?entry=library')
  expect(request.mock.calls[0][0]).toContain('entry=library')
  expect(wrapper.get('h1').text()).toBe('知识库')
  expect(wrapper.find('.votes').exists()).toBe(false)
  expect(wrapper.get('.message').text()).toContain('共 40 条')
  await wrapper.get('[aria-label="第 3 页"]').trigger('click')
  await flushPromises()
  expect(request.mock.lastCall?.[0]).toContain('page=3')
  await wrapper.get('[aria-label="每页条数"]').setValue('20')
  await flushPromises()
  expect(request.mock.lastCall?.[0]).toContain('page=1&limit=20')
  wrapper.unmount()
})
