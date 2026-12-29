// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { expect, it, vi } from 'vitest'
import PostSidebar from './PostSidebar.vue'

async function postRouter(hash = '') {
  const router = createRouter({history:createMemoryHistory(),routes:[
    {path:'/posts/:postId',name:'post',component:{template:'<div />'}},
  ]})
  await router.push('/posts/5?source=test' + hash)
  return router
}

it('waits for answers before aligning a shared comment link', async () => {
  const discussion = document.createElement('section')
  discussion.className = 'discussion'
  discussion.setAttribute('aria-busy','true')
  const comments = document.createElement('section')
  comments.id = 'comments'
  comments.scrollIntoView = vi.fn()
  discussion.append(comments)
  document.body.append(discussion)
  const router = await postRouter('#comments')
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({items:[]})))
  let render!: FrameRequestCallback
  vi.stubGlobal('requestAnimationFrame', (callback:FrameRequestCallback) => { render = callback; return 1 })
  vi.stubGlobal('cancelAnimationFrame', () => {})
  const wrapper = mount(PostSidebar, {
    props:{ post:{id:'5', boardId:'2', title:'问题', kind:'question', tags:[], publishedAt:'2026-12-20T00:00:00Z'} },
    global:{plugins:[router],stubs:{RouterLink:true}},
  })
  try {
    render(0)
    expect(comments.scrollIntoView).not.toHaveBeenCalled()
    discussion.setAttribute('aria-busy','false')
    await flushPromises()
    expect(comments.scrollIntoView).toHaveBeenCalledOnce()
    await wrapper.get('[href="#answers"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/posts/5?source=test#answers')
    await router.push({query:{source:'test'},hash:'#comments'})
    await flushPromises()
    expect(comments.scrollIntoView).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
    discussion.remove()
    vi.unstubAllGlobals()
  }
})

it('puts navigation inside the opened dialog and restores it on dismissal', async () => {
  const host = document.createElement('div')
  document.body.append(host)
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({items:[]})))
  vi.stubGlobal('requestAnimationFrame', () => 1)
  vi.stubGlobal('cancelAnimationFrame', () => {})
  const wrapper = mount(PostSidebar, {
    attachTo:document.body,
    props:{ post:{id:'5', boardId:'2', title:'问题', kind:'question', tags:[], publishedAt:'2026-12-20T00:00:00Z'} },
    global:{ plugins:[await postRouter()], provide:{searchHost:ref(host)}, stubs:{RouterLink:true} },
  })
  try {
    const dialog = wrapper.get('dialog').element
    dialog.showModal = () => { dialog.open = true }
    host.querySelector('button')!.click()
    await flushPromises()
    expect(dialog.open).toBe(true)
    expect(dialog.querySelector('nav [href="#answers"]')?.textContent).toBe('独立答案')
    await wrapper.get('dialog').trigger('close')
    await flushPromises()
    expect(dialog.querySelector('nav')).toBeNull()
    expect(wrapper.find('.post-sidebar > nav').exists()).toBe(true)
  } finally {
    wrapper.unmount()
    host.remove()
    vi.unstubAllGlobals()
  }
})
