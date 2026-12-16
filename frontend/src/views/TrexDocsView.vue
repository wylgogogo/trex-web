<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { marked } from 'marked'
import { BookOpen, Edit3, Eye, Save, Send, Upload } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'

const auth = useAuthStore()
const { toast } = useToast()
const published = ref('')
const draft = ref('')
const editing = ref(false)
const saving = ref(false)
const fileInputRef = ref<HTMLInputElement | null>(null)

const renderedHtml = computed(() => {
  const src = editing.value ? draft.value : published.value
  return marked.parse(src || '', { breaks: true }) as string
})

async function loadContent() {
  const res = await apiJson<{ success: boolean; published: string; draft: string | null }>('/trex/docs/content')
  if (res.success) {
    published.value = res.published || ''
    draft.value = res.draft ?? res.published ?? ''
  }
}

async function saveDoc(action: 'draft' | 'publish') {
  saving.value = true
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/trex/docs/content', {
      method: 'POST',
      body: JSON.stringify({ content: draft.value, action }),
    })
    if (res.success) {
      toast.success(res.message || '保存成功')
      if (action === 'publish') published.value = draft.value
    } else {
      toast.error(res.error || '保存失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络错误')
  } finally {
    saving.value = false
  }
}

async function handleImageUpload(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const fd = new FormData()
  fd.append('image', file)
  try {
    const res = await apiJson<{ success: boolean; markdown?: string; error?: string }>('/trex/docs/images', {
      method: 'POST',
      body: fd,
    })
    if (res.success && res.markdown) {
      draft.value += `\n${res.markdown}\n`
      toast.success('图片已上传并插入 Markdown')
    } else {
      toast.error(res.error || '上传失败')
    }
  } catch (err: any) {
    toast.error(err.message || '上传失败')
  } finally {
    input.value = ''
  }
}

onMounted(loadContent)
</script>

<template>
  <div class="space-y-4">
    <div class="px-card px-4 py-3 flex flex-wrap items-center justify-between gap-3">
      <div class="px-section-title flex items-center gap-2 text-sm">
        <BookOpen class="w-4 h-4 px-icon" />
        [ 系统使用文档 ]
      </div>
      <div v-if="auth.isAdmin" class="flex flex-wrap items-center gap-2">
        <button @click="editing = !editing" class="px-btn px-3 py-1.5 text-xs">
          <Eye v-if="editing" class="w-3.5 h-3.5 px-icon" />
          <Edit3 v-else class="w-3.5 h-3.5 px-icon" />
          {{ editing ? '[ 预览模式 ]' : '[ 编辑文档 ]' }}
        </button>
        <template v-if="editing">
          <input ref="fileInputRef" type="file" accept="image/*" class="hidden" @change="handleImageUpload" />
          <button @click="fileInputRef?.click()" class="px-btn px-btn-cyan px-3 py-1.5 text-xs">
            <Upload class="w-3.5 h-3.5 px-icon" /> [ 上传图片 ]
          </button>
          <button :disabled="saving" @click="saveDoc('draft')" class="px-btn px-btn-yellow px-3 py-1.5 text-xs">
            <Save class="w-3.5 h-3.5 px-icon" /> [ 保存草稿 ]
          </button>
          <button :disabled="saving" @click="saveDoc('publish')" class="px-btn px-btn-green-solid px-3 py-1.5 text-xs">
            <Send class="w-3.5 h-3.5 px-icon" /> [ 发布上线 ]
          </button>
        </template>
      </div>
    </div>

    <div class="grid gap-6" :class="editing ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'">
      <div v-if="editing" class="px-card p-4">
        <textarea v-model="draft" rows="26" class="px-textarea w-full h-full min-h-[600px] p-3 text-xs" />
      </div>

      <div class="px-card p-6 max-w-none overflow-x-auto">
        <article class="doc-markdown text-sm text-[#E6EDF3] leading-7 space-y-3" v-html="renderedHtml" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.doc-markdown :deep(h1) { font-family: "JetBrains Mono", "Microsoft YaHei", sans-serif; font-size: 1.4rem; font-weight: 700; color: #39FF88; margin-bottom: 0.75rem; border-bottom: 2px solid #303B4C; padding-bottom: 0.4rem; }
.doc-markdown :deep(h2) { font-family: "JetBrains Mono", "Microsoft YaHei", sans-serif; font-size: 1.15rem; font-weight: 700; color: #29D9FF; margin-top: 1.4rem; margin-bottom: 0.5rem; }
.doc-markdown :deep(h3) { font-size: 1rem; font-weight: 700; color: #FFD166; margin-top: 1rem; margin-bottom: 0.3rem; }
.doc-markdown :deep(ul), .doc-markdown :deep(ol) { padding-left: 1.4rem; list-style: square; }
.doc-markdown :deep(ol) { list-style: decimal; }
.doc-markdown :deep(code) { background: #0A0E14; border: 1px solid #303B4C; padding: 0.1rem 0.35rem; font-size: 0.85em; color: #29D9FF; }
.doc-markdown :deep(pre) { background: #0A0E14; border: 2px solid #303B4C; padding: 0.85rem; overflow-x: auto; }
.doc-markdown :deep(pre code) { border: none; padding: 0; background: transparent; color: #39FF88; }
</style>
