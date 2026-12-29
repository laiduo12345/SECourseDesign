<script setup lang="ts">
import { computed, ref } from 'vue'
import hljs from 'highlight.js/lib/common'
import MarkdownIt from 'markdown-it'
import 'highlight.js/styles/github-dark.css'

const props = defineProps<{ source: string }>()
const markdown = new MarkdownIt({
  html: false,
  linkify: false,
  breaks: true,
  highlight(source, language) {
    if (!language || !hljs.getLanguage(language)) return ''
    return hljs.highlight(source, { language, ignoreIllegals: true }).value
  },
})
markdown.disable('image')
markdown.validateLink = href => {
  try { return /^https?:\/\//i.test(href) && !!new URL(href).hostname } catch { return false }
}
markdown.renderer.rules.link_open = (tokens, index, options, _env, renderer) => {
  tokens[index].attrSet('rel', 'noreferrer noopener nofollow')
  return renderer.renderToken(tokens, index, options)
}
const fence = markdown.renderer.rules.fence!
markdown.renderer.rules.fence = (tokens, index, options, env, renderer) => {
  const lang = tokens[index].info.trim().split(/\s/)[0]
  const name = markdown.utils.escapeHtml(lang || '代码')
  const code = fence(tokens, index, options, env, renderer)
  return '<div class="code-block"><div class="code-head"><span>' + name +
    '</span><button type="button" data-copy>复制代码</button></div>' + code + '</div>'
}
const rendered = computed(() => markdown.render(props.source))
const status = ref('')
async function copy(event: MouseEvent) {
  const button = event.target
  if (!(button instanceof HTMLButtonElement) || !button.hasAttribute('data-copy')) return
  const code = button.closest('.code-block')?.querySelector('code')
  if (!code) return
  try {
    await navigator.clipboard.writeText(code.textContent ?? '')
    status.value = '已复制'
  } catch {
    window.getSelection()?.selectAllChildren(code)
    status.value = '请手动复制'
  }
  button.textContent = status.value
  setTimeout(() => {
    button.textContent = '复制代码'
    status.value = ''
  }, 2000)
}
</script>

<template>
  <div class="markdown" @click="copy" v-html="rendered"></div>
  <span class="copy-status" role="status" v-if="status">{{ status }}</span>
</template>

<style scoped>
.markdown { overflow-wrap: anywhere; line-height: 1.9; min-width: 0; font-size: 16px }
.markdown :deep(p), .markdown :deep(h2), .markdown :deep(h3) { margin: 1em 0 .6em }
.markdown :deep(pre) { overflow-x: auto; max-width: 100%; padding: 18px; border-radius: 10px; color: #ebf0ff; background: #17243c; font-size: 14px }
.markdown :deep(code) { font-family: Consolas, monospace }
.markdown :deep(:not(pre) > code) { background: var(--subtle); padding: 2px 5px; border-radius: 4px; font-size: .93em }
.markdown :deep(.code-block) { margin: 16px 0; background: #17243c; border-radius: 10px; overflow: hidden }
.markdown :deep(.code-block pre) { margin: 0; line-height: 1.65; padding: 14px 18px }
.markdown :deep(.code-head) { display: flex; align-items: center; justify-content: space-between; padding: 5px 16px; background: #22324d; color: #cddbf5; font: 13px/1.6 Consolas, monospace }
.markdown :deep(.code-head button) { background: transparent; border: 0; color: white; padding: 4px; font: 13px/1.6 "Microsoft YaHei", sans-serif; flex: none }
.markdown :deep(.code-head button:hover) { text-decoration: underline }
.markdown :deep(:is(h1,h2,h3)) { margin: 1.2em 0 .5em; line-height: 1.45 }
.markdown :deep(h1) { font-size: 1.45em }
.markdown :deep(h2) { font-size: 1.25em }
.markdown :deep(th), .markdown :deep(td) { padding: 6px 10px; border: 1px solid var(--line) }
.copy-status { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden }
.markdown :deep(table) { display: block; overflow-x: auto }
.markdown :deep(blockquote) { margin-left: 0; padding-left: 16px; border-left: 3px solid #b2c8fc; color: var(--muted) }
</style>
