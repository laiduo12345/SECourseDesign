// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { expect, it, vi } from 'vitest'
import PostSidebar from './PostSidebar.vue'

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
