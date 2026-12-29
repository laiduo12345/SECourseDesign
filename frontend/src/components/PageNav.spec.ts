// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import PageNav from './PageNav.vue'

it('keeps first and last reachable, limits page buttons and rejects invalid jumps', async () => {
  const view = mount(PageNav, { props: { label:'帖子', total: 901, page: 45, size:10, sizes:[10,20] } })
  expect(view.get('[aria-current]').text()).toBe('45')
  expect(view.findAll('.numbers button').map(b => b.text())).toEqual(['‹','1','44','45','46','91','›'])
  for (const value of ['0', '92', '2.5', '45', '91']) {
    await view.get('input').setValue(value)
    await view.get('form').trigger('submit')
  }
  expect(view.emitted('go')).toEqual([[91]])
  await view.get('select').setValue('20')
  expect(view.emitted('resize')).toEqual([[20]])
  await view.setProps({ page: 91 })
  expect(view.get('[aria-label="下一页"]').attributes('disabled')).toBeDefined()
  expect(view.get('input').element.value).toBe('')
  await view.setProps({ page:3, total:60 })
  expect(view.findAll('.numbers button').map(b => b.text())).toEqual(['‹','1','2','3','4','5','6','›'])
})
