// @vitest-environment jsdom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Discussion from './Discussion.vue'

it('escapes comments and reloads current adoption after a stale receipt', async () => {
  const request = vi.fn(async (path: string) => {
    if (path.endsWith('/comments')) return {items: [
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
  await wrapper.findAll('article')[2].get('button').trigger('click')
  await flushPromises()
  expect(wrapper.findAll('mark')).toHaveLength(1)
  expect(wrapper.findAll('article')[3].get('mark').text()).toBe('已采纳')
  expect(request.mock.calls.filter(([path]) => path.endsWith('/answers'))).toHaveLength(2)
  await wrapper.setProps({postId:'2', question:false})
  await flushPromises()
  expect(wrapper.text()).not.toContain('独立答案')
})
