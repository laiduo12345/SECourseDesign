// @vitest-environment jsdom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Discussion from './Discussion.vue'

it('escapes comments and reloads current adoption after a stale receipt', async () => {
  const request = vi.fn(async (path: string) => {
    if (path.split('?')[0].endsWith('/comments')) return {items: [
      {commentId:'1', body:'<img src=x onerror=alert(1)>', authorId:'3'},
      {commentId:'2', parentId:'1', body:'reply', authorId:'2'}
    ]}
    if (path.endsWith('/adoption')) return {answerNo:1, changed:true}
    return {items: [
      {answerNo:1, body:'first', authorId:'3', adopted:false},
      {answerNo:2, body:'second', authorId:'2', adopted:true}
    ]}
  })
  const wrapper = mount(Discussion, {props: {
    question:true, canWrite:true, isAuthor:true, postId:'1', request: request as any
  }})
  await flushPromises()
  expect(wrapper.find('img').exists()).toBe(false)
  expect(wrapper.findAll('article')).toHaveLength(4)
  await wrapper.get('#answer-1 button').trigger('click')
  await flushPromises()
  expect(wrapper.findAll('mark')).toHaveLength(1)
  expect(wrapper.get('#answer-2 mark').text()).toBe('已采纳')
  expect(request.mock.calls.filter(([path]) => path.split('?')[0].endsWith('/answers'))).toHaveLength(2)
  await wrapper.setProps({postId:'2', question:false})
  await flushPromises()
  expect(wrapper.text()).not.toContain('独立答案')
})

it('keeps top-level and inline inputs separate, including when a long thread is folded', async () => {
  const writes: unknown[] = []
  const items = Array.from({length: 5}, (_, index) => ({
    commentId:String(index + 1), authorId:'1', body:'评论' + index,
    ...(index ? {parentId:String(index)} : {}),
  }))
  const request = async (_path:string, options?: RequestInit) => {
    if (options) writes.push(JSON.parse(String(options.body)))
    const root = {...items[0], replyCount:4}
    return { items:[root, ...items.slice(1, _path.includes('threadId=') ? 5 : 3)], total:1 }
  }
  const wrapper = mount(Discussion, { attachTo:document.body, props: {
    question:false, canWrite:true, isAuthor:false, postId:'1', request:request as any
  }})
  try {
    await flushPromises()
    expect(wrapper.findAll('#comments article')).toHaveLength(3)
    await wrapper.get('#comments > form textarea').setValue('另发一条评论')
    await wrapper.get('.thread .more').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.thread .child')).toHaveLength(4)
    await wrapper.get('#reply-button-5').trigger('click')
    expect(document.activeElement).toBe(wrapper.get('#reply-text-5').element)
    await wrapper.get('#reply-text-5').setValue('回复最后一条')
    await wrapper.get('#reply-button-3').trigger('click')
    expect(wrapper.get<HTMLTextAreaElement>('#reply-text-3').element.value).toBe('')
    await wrapper.get('#reply-button-5').trigger('click')
    await wrapper.get('article form').trigger('submit')
    await flushPromises()
    expect(writes).toEqual([{body:'回复最后一条', parentId:'5'}])
    expect(wrapper.get<HTMLTextAreaElement>('#comments > form textarea').element.value).toBe('另发一条评论')
  } finally { wrapper.unmount() }
})

it.each([['answer-2','write-answer'],['comment-3','write-comment'],['reply-2-9-3-12','reply-text-12']])(
  'resumes a login intent after asynchronous pages resolve (%s)', async (intent, id) => {
    const request = vi.fn(async (path:string) => path.includes('threadId=9')
      ? {items:[{commentId:'9',authorId:'1',replyCount:12},{commentId:'12',authorId:'2',parentId:'9'}],total:12}
      : {items:path.includes('comments') ? [{commentId:'9',authorId:'1',replyCount:12}] : [],total:30})
    const view = mount(Discussion,{attachTo:document.body,props:{
      question:true,canWrite:true,isAuthor:false,postId:'1',intent:'#write-'+intent,request:request as any,
    }})
    try {
      await flushPromises()
      expect(document.activeElement?.id).toBe(id)
      expect(view.emitted('resumed')).toHaveLength(1)
      expect(request.mock.calls.some(([path])=>path.includes('page='+intent.split('-')[1]))).toBe(true)
    } finally { view.unmount() }
  })

it.each([true,false])('focuses an explanation when a reply cannot be resumed (locked=%s)',async locked=>{
  const view=mount(Discussion,{attachTo:document.body, props:{
    question:true,canWrite:!locked,locked,isAuthor:false,postId:'1',intent:'#write-reply-1-9-1-12',
    request:vi.fn(async()=>({items:[]})) as any,
  }})
  try {
    await flushPromises()
    expect(document.activeElement?.textContent).toContain(locked?'帖子已锁定':'原回复已不可见')
    expect(view.find('#reply-text-12').exists()).toBe(false)
    await view.get('.notice button').trigger('click')
    expect(document.activeElement?.id).toBe('comments')
  } finally {view.unmount()}
})
