// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { expect, it, vi } from 'vitest'
import PostSidebar from './PostSidebar.vue'

it('waits for answers before aligning a shared comment link', async () => {
  const discussion = document.createElement('section')
  discussion.className = 'discussion'
  discussion.setAttribute('aria-busy','true')
  const comments = document.createElement('section')
  comments.id = 'comments'
  comments.scrollIntoView = vi.fn()
  discussion.append(comments)
  document.body.append(discussion)
  history.replaceState(null,'','#comments')
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({items:[]})))
  let render!: FrameRequestCallback
  vi.stubGlobal('requestAnimationFrame', (callback:FrameRequestCallback) => { render = callback; return 1 })
  vi.stubGlobal('cancelAnimationFrame', () => {})
  const wrapper = mount(PostSidebar, {
    props:{ post:{id:'5', boardId:'2', title:'问题', kind:'question', tags:[], publishedAt:'2026-12-20T00:00:00Z'} },
    global:{stubs:{RouterLink:true}},
  })
  try {
    render(0)
    expect(comments.scrollIntoView).not.toHaveBeenCalled()
    discussion.setAttribute('aria-busy','false')
    await flushPromises()
    expect(comments.scrollIntoView).toHaveBeenCalledOnce()
  } finally {
    wrapper.unmount()
    discussion.remove()
    history.replaceState(null,'',location.pathname)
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
    global:{ provide:{searchHost:ref(host)}, stubs:{RouterLink:true} },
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
