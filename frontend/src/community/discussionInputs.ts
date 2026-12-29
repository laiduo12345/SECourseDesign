import { inject, provide, ref, type InjectionKey } from 'vue'

function createInputs() {
  return {
    comment: ref(''), answer: ref(''), parent: ref<string>(),
    replies: ref<Record<string, string>>({}),
    answerPage: ref(1), commentPage: ref(1),
    expanded: ref<Record<string, number>>({}),
    keys: new Map<string, string>(),
  }
}
type Inputs = ReturnType<typeof createInputs>
const key: InjectionKey<(postId: string) => Inputs> = Symbol('discussion-inputs')

// The detail view is keyed by member. Its children remount during visibility checks.
// Never persist another member's inputs or previously visible post content.
export function provideDiscussionInputs() {
  let current: { postId: string; inputs: Inputs } | undefined
  provide(key, postId => {
    if (current?.postId !== postId) current = { postId, inputs: createInputs() }
    return current.inputs
  })
  return () => { current = undefined }
}
export function useDiscussionInputs(postId: string) {
  return inject(key, undefined)?.(postId) ?? createInputs()
}
