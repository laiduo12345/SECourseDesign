// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Discussion from './Discussion.vue'

it('uses public names, distinguishes authors with the same name and falls back to member IDs',async()=>{
  const request = vi.fn(async (path:string) => path.includes('answers') ?
    {items:[{authorId:'2',authorName:'苏禾',answerNo:1,body:'解答',adopted:false}]} :
    {items:[
      {commentId:'11',authorId:'2',authorName:'苏禾',body:'评论',replyCount:2},
      {commentId:'12',authorId:'3',authorName:'苏禾',parentId:'11',parentName:'苏禾',body:'追问'},
      {commentId:'13',authorId:'4',parentId:'12',parentName:'苏禾',body:'回复'},
    ]})
  const view=mount(Discussion,{props:{
    postId:'1',owner:'2',question:true,canWrite:true,isAuthor:false,request:request as any,
  }})
  try {
    await flushPromises()
    expect(view.findAll('.owner')).toHaveLength(2)
    expect(view.findAll('a[href="/members/2"]')).toHaveLength(2)
    expect(view.get('a[href="/members/3"]').text()).toBe('苏禾')
    expect(view.text()).toContain('回复 苏禾')
    expect(view.text()).toContain('成员 4')
    await view.get('#reply-button-12').trigger('click')
    expect(view.get('#reply-text-12').attributes('placeholder')).toContain('苏禾')
    expect(request).toHaveBeenCalledTimes(2)
  } finally { view.unmount() }
})
