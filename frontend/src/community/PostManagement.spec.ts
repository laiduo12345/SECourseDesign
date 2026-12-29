// @vitest-environment jsdom
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { setCsrfToken, type Schema } from '../api/client'
import { useSession } from '../session'
import PostDetailView from '../views/PostDetailView.vue'

const original: Schema['Post'] = {
  version: 3, bodyMarkdown: '原正文',
  summary: {id: '81', authorId: '7', boardId: '2', kind: 'article', title: '首版',
    tags: ['SQL', 'C++'], publishedAt: '2026-01-02T00:00:00Z'},
}
const catalog = { boards: [{id:'2', name:'数据库'}, {id:'5', name:'服务端'}] }
const response = (data: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(data), {status})

enableAutoUnmount(afterEach)
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false }
  setCsrfToken('token')
})
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

async function setup(member = '7', post = original, role = 'member', grants: string[] = []) {
  const read = vi.fn().mockResolvedValueOnce(response(post))
  const write = vi.fn()
  vi.stubGlobal('fetch', (url: string, init: RequestInit) => {
    if (url.endsWith('/session')) {
      // The client revalidates the session on a forbidden cross-board transfer.
      return Promise.resolve(response({csrfToken:'token',memberId:member || undefined,roles:[role],grantedBoards:grants}))
    }
    if (url.endsWith('/catalog')) return Promise.resolve(response(catalog))
    return init.method ? write(url, init) : read(url)
  })
  const pinia = createPinia()
  const session = useSession(pinia)
  await session.restore()
  const router = createRouter({history:createMemoryHistory(), routes:[
    {path:'/', component:{template:'<main>列表</main>'}},
    {path:'/posts/:postId', component:PostDetailView},
    {path:'/members/:memberId', name:'member', component:{template:'<main>成员主页</main>'}},
  ]})
  await router.push('/posts/81')
  const view = mount(RouterView, {global:{plugins:[pinia,router],stubs:{Discussion:true,ReportForm:true,PostSidebar:true}}})
  await flushPromises()
  async function click(label: string) {
    const button = view.findAll('button').find(b => b.text() === label)
    expect(button, label).toBeDefined()
    await button!.trigger('click')
    await flushPromises()
  }
  async function submit() {
    await view.get('dialog form').trigger('submit')
    await flushPromises()
  }
  return {view, read, write, router, session, click, submit}
}

it.each(['', '12'])('hides author controls from guest or another member (%s)', async member => {
  const {view} = await setup(member, original, member ? 'admin' : 'guest')
  expect(view.text()).not.toContain('编辑帖子')
  expect(view.text()).not.toContain('删除帖子')
})

it('prefills the post and discards edits on cancel or Escape without writing', async () => {
  const {view, click, write} = await setup()
  await click('编辑帖子')
  expect(view.get('select').element.value).toBe('2')
  expect(view.get('select').element.disabled).toBe(true)
  expect(view.get('textarea').element.value).toBe('原正文')
  await view.get('textarea').setValue('  ')
  expect(view.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await click('取消')
  await click('编辑帖子')
  expect(view.get('textarea').element.value).toBe('原正文')
  await view.get('dialog').trigger('cancel')
  expect(view.find('dialog').exists()).toBe(false)
  expect(write).not.toHaveBeenCalled()
})

it('retries the same version and key, changes keys on edits and refreshes the original URL', async () => {
  const {view, click, read, write, router, submit} = await setup()
  write.mockRejectedValueOnce(new Error()).mockResolvedValueOnce(response({message:'请调整标题'},422))
    .mockResolvedValueOnce(response({postId:'81'}))
  await click('编辑帖子')
  const [title, tags] = view.findAll('input')
  expect(title.element.value).toBe('首版')
  await title.setValue('修订')
  await view.get('textarea').setValue('  新正文')
  await click('SQL ×')
  await tags.setValue('Vue，Web, Vue')
  await submit()
  expect(view.get('[role=alert]').text()).toContain('重试')
  expect(view.get('textarea').element.value).toBe('  新正文')
  const [url, first] = write.mock.calls[0]
  expect(url).toBe('/api/v1/posts/81')
  expect(first.method).toBe('PUT')
  expect(first.headers.get('X-CSRF-Token')).toBe('token')
  expect(first.headers.get('X-Post-Version')).toBe('3')
  expect(first.headers.get('Idempotency-Key')).toBeTruthy()
  expect(JSON.parse(first.body)).toEqual({title:'修订', bodyMarkdown:'  新正文', boardId:'2', tags:['C++','Vue','Web']})
  await submit()
  expect(write.mock.calls[1][1].headers.get('Idempotency-Key')).toBe(first.headers.get('Idempotency-Key'))
  expect(write.mock.calls[1][1].body).toBe(first.body)
  expect(view.get('[role=alert]').text()).toContain('请调整标题')
  await title.setValue('终版')
  read.mockResolvedValueOnce(response({...original,version:4,summary:{...original.summary,title:'终版'}}))
  await submit()
  expect(write.mock.calls[2][1].headers.get('Idempotency-Key')).not.toBe(first.headers.get('Idempotency-Key'))
  expect(router.currentRoute.value.path).toBe('/posts/81')
  expect(view.get('h1').text()).toBe('终版')
  expect(view.find('dialog').exists()).toBe(false)
})

it.each([
  {role:'member', grants:['2','5'], allowed:false},
  {role:'moderator', grants:['2'], allowed:false},
  {role:'moderator', grants:['5'], allowed:false},
  {role:'moderator', grants:['2','5'], allowed:true},
  {role:'admin', grants:[], allowed:true},
])('matches board transfer permissions for $role with $grants', async ({role, grants, allowed}) => {
  const {view, click} = await setup('7', original, role, grants)
  await click('编辑帖子')
  expect(view.get('select').element.disabled).toBe(!allowed)
  expect(view.find('option[value="5"]').exists()).toBe(allowed)
})

it('preserves external identity and keeps the form open if the server denies a transfer', async () => {
  const external: Schema['Post'] = {version:1,summary:{...original.summary,kind:'external'},originalUrl:'https://example.org/'}
  const {view, click, write, submit} = await setup('7', external, 'moderator', ['2','5'])
  write.mockResolvedValueOnce(response({message:'板块权限不足'},403))
  await click('编辑帖子')
  await view.get('select').setValue('5')
  await submit()
  expect(JSON.parse(write.mock.calls[0][1].body)).toEqual({title:'首版', tags:['SQL','C++'],boardId:'5'})
  expect(view.get('[role=alert]').text()).toContain('板块权限不足')
  expect(view.get('select').element.value).toBe('5')
})

it('keeps the draft across tab switches and refuses to overwrite a newer version', async () => {
  const {view, click, read, write, submit} = await setup()
  await click('编辑帖子')
  await view.get('textarea').setValue('待合并内容')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(read).toHaveBeenCalledTimes(1)
  write.mockResolvedValueOnce(response({code:'POST_VERSION_CONFLICT',message:'帖子已更新'},409))
  await submit()
  expect(view.get('[role=alert]').text()).toContain('帖子已更新')
  expect(view.get('textarea').element.value).toBe('待合并内容')
  await submit()
  expect(write).toHaveBeenCalledTimes(1)
  read.mockResolvedValueOnce(response({...original,version:4,bodyMarkdown:'其他窗口'}))
  await click('放弃修改并刷新')
  expect(view.get('.markdown').text()).toBe('其他窗口')
})

it('requires deletion confirmation, guards double submit and retries a lost 204 without a body', async () => {
  const {view, click, write, router, session, submit} = await setup()
  await click('删除帖子')
  await click('取消')
  expect(write).not.toHaveBeenCalled()
  expect(view.get('h1').text()).toBe('首版')
  await click('删除帖子')
  let reject!: () => void
  write.mockReturnValueOnce(new Promise((_, fail) => { reject = fail }))
  await submit()
  await submit()
  await view.get('dialog').trigger('cancel')
  expect(write).toHaveBeenCalledTimes(1)
  reject()
  await flushPromises()
  const [url, options] = write.mock.calls[0]
  expect(url).toBe('/api/v1/posts/81')
  expect(options.method).toBe('DELETE')
  expect(options.body).toBeUndefined()
  expect(options.headers.get('X-Post-Version')).toBe('3')
  expect(options.headers.get('Idempotency-Key')).toBeTruthy()
  write.mockResolvedValueOnce(response(null,204))
  await submit()
  expect(write.mock.calls[1][1].headers.get('Idempotency-Key')).toBe(options.headers.get('Idempotency-Key'))
  expect(router.currentRoute.value.path).toBe('/')
  expect(session.notice).toContain('已删除')
})

it('does not navigate away from another post when a late deletion completes', async () => {
  const {view, click, write, read, router, submit} = await setup()
  let finish!: (res: Response) => void
  write.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  await click('删除帖子')
  await submit()
  read.mockResolvedValueOnce(response({...original,summary:{...original.summary,id:'82',title:'另一篇'}}))
  await router.push('/posts/82')
  await flushPromises()
  finish(response(null,204))
  await flushPromises()
  expect(view.get('h1').text()).toBe('另一篇')
  expect(router.currentRoute.value.path).toBe('/posts/82')
})
