// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import type { Schema } from '../api/client'
import DraftEditor from './DraftEditor.vue'

const boards = [{ id: '1', name: '工程实践' }]
const kinds = ['article', 'discussion', 'question', 'external'] as const

it.each(kinds)('loads and submits a complete %s draft', async kind => {
  const initial: Schema['Draft'] = {
    kind, title: '排障记录', boardId: '1', bodyMarkdown: '记录',
    tags: ['Vue', 'Markdown'],
    ...(kind === 'external' ? {
      originalUrl: 'https://example.org/post', source: '示例博客', reason: '有复现步骤',
    } : {}),
  }
  const editor = mount(DraftEditor, { props: { initial, boards } })
  expect(editor.get('select').element.value).toBe(kind)
  await editor.get('form').trigger('submit')
  expect(editor.emitted('submit')?.[0]?.[0]).toEqual(initial)
})

it('keeps external notes, article text and a public summary separate across kind changes', async () => {
  const initial: Schema['Draft'] = {
    kind: 'external', title: '推荐', boardId: '1', originalUrl: 'https://example.org/a',
    source: '原站', reason: '实测', bodyMarkdown: '私有内容',
  }
  const editor = mount(DraftEditor, { props: { initial, boards } })
  const kind = editor.get('select')
  const body = () => editor.get<HTMLTextAreaElement>('textarea[id$="-bodyMarkdown"]')
  const summary = () => editor.get<HTMLTextAreaElement>('textarea[id$="-summary"]')
  expect(summary().element.value).toBe('')
  await summary().setValue('公开摘要')
  await kind.setValue('article')
  expect(body().element.value).toBe('')
  await body().setValue('站内文章')
  await kind.setValue('external')
  expect(body().element.value).toBe('私有内容')
  await summary().setValue('   ')
  await editor.get('form').trigger('submit')
  expect(editor.emitted('submit')?.[0]).toEqual([{ ...initial, tags: [] }])
})

it('saves partial content and focuses invalid fields without clearing inputs', async () => {
  const editor = mount(DraftEditor, { attachTo: document.body, props: { boards } })
  try {
    await editor.get('textarea').setValue('    partial draft')
    await editor.get('input[placeholder]').setValue('Vue，Markdown')
    await editor.get('.draft-actions button[type=button]').trigger('click')
    expect(editor.emitted('save')?.[0]?.[0]).toMatchObject({
      kind: 'article', title: undefined, boardId: undefined,
      bodyMarkdown: '    partial draft', tags: ['Vue', 'Markdown'],
    })
    await editor.get('form').trigger('submit')
    await flushPromises()
    expect(editor.emitted('submit')).toBeUndefined()
    expect(document.activeElement).toBe(editor.get('input').element)
    expect(editor.get('textarea').element.value).toBe('    partial draft')
    expect(editor.get<HTMLInputElement>('input[placeholder]').element.value).toBe('Vue，Markdown')
  } finally {
    editor.unmount()
  }
})

it('requires external fields on submit and only emits them for external drafts', async () => {
  const editor = mount(DraftEditor, {
    props: { boards, initial: { kind: 'external', title: '推荐', boardId: '1' } },
  })
  await editor.get('form').trigger('submit')
  expect(editor.findAll('[role=alert]')).toHaveLength(3)
  await editor.get('input[inputmode=url]').setValue('https://example.org/post')
  await editor.get('select').setValue('discussion')
  await editor.get('.draft-actions button[type=button]').trigger('click')
  expect(editor.emitted('save')?.[0]?.[0]).not.toHaveProperty('originalUrl')
  expect(editor.find('input[inputmode=url]').exists()).toBe(false)
})

it('highlights supported code blocks and renders raw HTML as text', async () => {
  const editor = mount(DraftEditor, { props: { boards } })
  const code = 'const value = 1;\n  console.log(value);\n'
  const fence = '```'
  await editor.get('textarea').setValue(
    fence + 'javascript\n' + code + fence + '\n\n' +
    '<script>sample</script>\n\n<button onclick="sample">HTML</button>\n\n' +
    '[valid](https://example.org) [local](file:///example.txt)',
  )
  expect(editor.get('pre code').element.textContent).toBe(code)
  expect(editor.find('.hljs-keyword').exists()).toBe(true)
  expect(editor.find('.markdown script').exists()).toBe(false)
  expect(editor.find('.markdown [onclick]').exists()).toBe(false)
  expect(editor.findAll('.markdown a').map(link => link.attributes('href'))).toEqual(['https://example.org'])
})

it('preserves existing tags when an author edits only the title', async () => {
  const tags = ['A,B', 'Web，Tech']
  const editor = mount(DraftEditor, { props: { boards, initial: { kind: 'article', tags } } })
  try {
    await editor.get('input[id$="-title"]').setValue('新标题')
    await editor.get('.draft-actions button[type=button]').trigger('click')
    expect(editor.emitted('save')?.[0]?.[0]).toMatchObject({ tags })
    const input = editor.get<HTMLInputElement>('input[id$="-tags"]')
    await input.setValue(input.element.value + ', Vue，Vue')
    await editor.get('.draft-actions button[type=button]').trigger('click')
    expect(editor.emitted('save')?.[1]?.[0]).toMatchObject({ tags: [...tags, 'Vue'] })
  } finally { editor.unmount() }
})

it('focuses the earliest invalid field when the URL is malformed and source and reason are empty', async () => {
  const editor = mount(DraftEditor, {
    attachTo: document.body,
    props: { boards, initial: {
      kind: 'external', title: '推荐', boardId: '1', originalUrl: 'invalid',
    } },
  })
  try {
    await editor.get('form').trigger('submit')
    await flushPromises()
    expect(editor.findAll('[role=alert]')).toHaveLength(3)
    expect(document.activeElement).toBe(editor.get('input[id$="-originalUrl"]').element)
  } finally { editor.unmount() }
})


it('formats selected text, keeps the selection, and omits private notes from the preview', async () => {
  const editor = mount(DraftEditor, {attachTo:document.body, props:{boards}})
  try {
    const field = editor.get('textarea')
    await field.setValue('选择我')
    field.element.setSelectionRange(0,2)
    await editor.get('.formatting button:nth-child(2)').trigger('click')
    expect(field.element.value).toBe('**选择**我')
    expect(editor.get('.markdown strong').text()).toBe('选择')
    expect(document.activeElement).toBe(field.element)
    await editor.get('select').setValue('external')
    await editor.get('textarea').setValue('不可公开')
    await editor.get('[id$="-summary"]').setValue('公开摘要')
    expect(editor.get('.draft-preview').text()).toContain('公开摘要')
    expect(editor.get('.draft-preview').text()).not.toContain('不可公开')
  } finally { editor.unmount() }
})
