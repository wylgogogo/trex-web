import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { TrexTask } from '../types'

export const useTrexDraftStore = defineStore('trexDraft', () => {
  const draft = ref<TrexTask | null>(null)

  function setDraft(task: TrexTask) {
    draft.value = JSON.parse(JSON.stringify(task))
  }

  function consumeDraft(): TrexTask | null {
    const val = draft.value
    draft.value = null
    return val
  }

  return { draft, setDraft, consumeDraft }
})
