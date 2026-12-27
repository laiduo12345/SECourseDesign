// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { apiRequest } from '../api/client'
import ReportForm from './ReportForm.vue'

vi.mock('../api/client', () => ({ apiRequest: vi.fn(), explain: () => '网络暂不可用' }))

it('keeps the same key on a retry and reports only the selected reply', async () => {
  const request = vi.mocked(apiRequest)
  request.mockRejectedValueOnce(new Error()).mockResolvedValueOnce({reportId:'25', status:'accepted'})
  const view = mount(ReportForm, {props:{postId:'11'}, global:{stubs:{RouterLink:true}}})
  view.get('dialog').element.showModal = vi.fn()
  view.vm.open('3')
  await view.get('textarea').setValue('广告内容')
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('网络')
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(request.mock.calls[1]).toEqual(request.mock.calls[0])
  expect(request.mock.calls[0][0]).toBe('/reports')
  expect(JSON.parse(String(request.mock.calls[0][1]?.body))).toEqual({
    commentId:'3', category:'广告', description:'广告内容'
  })
  expect(view.get('[role=status]').text()).toContain('#25')
})
