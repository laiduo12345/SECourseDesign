<script setup lang="ts">
import { computed } from 'vue'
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
const rendered = computed(() => markdown.render(props.source))
</script>

<template>
  <div class="markdown" v-html="rendered"></div>
</template>

<style scoped>
.markdown { overflow-wrap: anywhere; line-height: 1.9; min-width: 0; font-size: 16px }
.markdown :deep(p), .markdown :deep(h2), .markdown :deep(h3) { margin: 1em 0 .6em }
.markdown :deep(pre) { overflow-x: auto; max-width: 100%; padding: 18px; border-radius: 10px; color: #ebf0ff; background: #17243c; font-size: 14px }
.markdown :deep(code) { font-family: Consolas, monospace }
.markdown :deep(table) { display: block; overflow-x: auto }
.markdown :deep(blockquote) { margin-left: 0; padding-left: 16px; border-left: 3px solid #b2c8fc; color: var(--muted) }
</style>
