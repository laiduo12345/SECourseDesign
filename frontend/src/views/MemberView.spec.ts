// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, it, vi } from 'vitest'
import { useSession } from '../session'
import MemberView from './MemberView.vue'

const publicProfile = { memberId: '12', profile: { nickname: '林舟', bio: '工程经验' }, publicCount: 1 }
const response = (value: unknown) => new Response(JSON.stringify(value))

function mountProfile(viewer?: string) {
  const pinia = createPinia()
  useSession(pinia).memberId = viewer
  return mount(MemberView, {
    props: { memberId: '12' },
    global: { plugins: [pinia], stubs: { RouterLink: { props: ['to'], template: '<a><slot /></a>' } } },
  })
}

it('shows a public profile and author-filtered contributions without visitor edit controls', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(response(publicProfile))
    .mockResolvedValueOnce(response({ items: [{
      id: '31', title: '公开推荐', kind: 'external', publishedAt: '2026-01-01', excerpt: '公开摘要',
    }], nextCursor: 'author+page' }))
    .mockResolvedValueOnce(response({ items: [] }))
  vi.stubGlobal('fetch', request)
  const view = mountProfile('23')
  try {
    await flushPromises()
    expect(view.get('h1').text()).toBe('林舟')
    expect(view.text()).toContain('公开推荐')
    expect(view.text()).not.toContain('编辑资料')
    expect(request.mock.calls[1]?.[0]).toBe('/api/v1/posts?authorId=12&entry=latest')
    await view.get('button').trigger('click')
    await flushPromises()
    expect(request.mock.calls[2]?.[0]).toBe('/api/v1/posts?authorId=12&entry=latest&cursor=author%2Bpage')
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})

it('validates and saves the owner form without passing a target member ID', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(response({ ...publicProfile, publicCount: 0 }))
    .mockResolvedValueOnce(response({ items: [] }))
    .mockResolvedValueOnce(response({ ...publicProfile, profile: { nickname: '新昵称', techStack: 'Vue' }, publicCount: 0 }))
  vi.stubGlobal('fetch', request)
  const view = mountProfile('12')
  try {
    await flushPromises()
    expect(view.text()).toContain('暂无公开贡献')
    await view.get('header button').trigger('click')
    await view.get('#profile-nickname').setValue('   ')
    await view.get('form').trigger('submit')
    expect(view.get('#profile-nickname-error').text()).toContain('请输入昵称')
    expect(request).toHaveBeenCalledTimes(2)
    await view.get('#profile-nickname').setValue('新昵称')
    await view.get('textarea').setValue('')
    await view.get('label:last-of-type input').setValue('Vue')
    await view.get('form').trigger('submit')
    await flushPromises()
    const [path, options] = request.mock.calls[2]
    expect(path).toBe('/api/v1/me/profile')
    expect(options.method).toBe('PUT')
    expect(JSON.parse(options.body)).toEqual({ nickname: '新昵称', techStack: 'Vue' })
    expect(view.get('h1').text()).toBe('新昵称')
    expect(view.find('form').exists()).toBe(false)
  } finally {
    view.unmount()
    vi.unstubAllGlobals()
  }
})
