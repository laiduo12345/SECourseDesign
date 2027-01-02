import { onBeforeUnmount, ref, watch } from 'vue'
import { apiRequest, explain, isWriteRejected, writeOptions } from '../api/client'
import { useSession } from '../session'

type Change = { postId: string; ignored: boolean }

// Own the undo targets outside the rows. The successful PUT removes its own row.
export function usePostFilters(changed: (event: Change) => void) {
  const session = useSession()
  const undoIds = ref<string[]>([])
  const pendingId = ref('')
  const filterError = ref('')
  const keys = new Map<string, string>()
  let generation = 0

  function reset() {
    generation++
    keys.clear()
    pendingId.value = filterError.value = ''
    undoIds.value = []
  }
  watch(() => session.memberId, reset, { flush: 'sync' })
  onBeforeUnmount(reset)

  async function setIgnored(postId: string, ignored: boolean) {
    if (!session.memberId || pendingId.value || undoIds.value.includes(postId) === ignored) return
    const current = generation
    const key = keys.get(postId) ?? crypto.randomUUID()
    keys.set(postId, key)
    pendingId.value = postId
    filterError.value = ''
    try {
      await apiRequest('/me/filters/' + postId, writeOptions(ignored ? 'PUT' : 'DELETE', undefined, key))
    } catch (e) {
      if (current !== generation) return
      if (isWriteRejected(e)) keys.delete(postId)
      filterError.value = explain(e)
      return
    } finally {
      if (current === generation) pendingId.value = ''
    }
    if (current !== generation) return
    keys.delete(postId)
    undoIds.value = ignored ? [...undoIds.value, postId] : undoIds.value.filter(id => id !== postId)
    changed({ postId, ignored })
  }

  return { undoIds, pendingId, filterError, setIgnored }
}
