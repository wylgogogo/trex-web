<script setup lang="ts">
import { useRouter } from 'vue-router'
import { X } from 'lucide-vue-next'
import { useToast, type ToastItem } from '../composables/useToast'

const router = useRouter()
const { toasts, dismissToast, pauseToast, resumeToast } = useToast()

function badgeText(type: ToastItem['type']) {
  if (type === 'success') return '[成功]'
  if (type === 'error') return '[错误]'
  if (type === 'warning') return '[告警]'
  return '[提示]'
}

function toneClasses(type: ToastItem['type']) {
  if (type === 'success') return 'bg-[#122E20] border-[#39FF88] text-[#39FF88]'
  if (type === 'error') return 'bg-[#36111B] border-[#FF4D6D] text-[#FF4D6D]'
  if (type === 'warning') return 'bg-[#332810] border-[#FFD166] text-[#FFD166]'
  return 'bg-[#0E2836] border-[#29D9FF] text-[#29D9FF]'
}

function handleAction(item: ToastItem) {
  if (item.action?.to) {
    router.push(item.action.to)
  } else if (item.action?.onClick) {
    item.action.onClick()
  }
  dismissToast(item.id)
}
</script>

<template>
  <div
    class="fixed top-16 right-4 z-[90] flex flex-col gap-2.5 w-[calc(100vw-2rem)] max-w-md pointer-events-none"
    aria-live="polite"
  >
    <TransitionGroup name="px-toast">
      <div
        v-for="item in toasts"
        :key="item.id"
        @mouseenter="pauseToast(item.id)"
        @mouseleave="resumeToast(item.id)"
        class="pointer-events-auto border-2 px-3.5 py-2.5 font-mono text-xs shadow-[4px_4px_0_#05070A]"
        :class="toneClasses(item.type)"
      >
        <div class="flex items-start justify-between gap-2.5">
          <div class="min-w-0 flex-1 space-y-1.5">
            <div class="font-bold leading-relaxed break-words">
              <span class="mr-1">{{ badgeText(item.type) }}</span>
              <span class="text-[#E6EDF3] font-normal">{{ item.text }}</span>
            </div>

            <ul v-if="item.steps?.length" class="space-y-0.5 text-[11px] text-[#CBD5E1]">
              <li v-for="(step, idx) in item.steps" :key="idx">&gt; [完成] {{ step }}</li>
            </ul>

            <div v-if="item.action" class="pt-0.5">
              <button
                type="button"
                @click="handleAction(item)"
                class="px-btn px-btn-green-solid px-2.5 py-1 text-[11px]"
              >
                {{ item.action.label }}
              </button>
            </div>
          </div>

          <button
            type="button"
            @click="dismissToast(item.id)"
            class="shrink-0 p-1 text-[#CBD5E1] hover:text-[#FFFFFF] border border-transparent hover:border-[#4A5B73] cursor-pointer"
            aria-label="关闭通知"
            title="关闭"
          >
            <X class="w-3.5 h-3.5 px-icon" />
          </button>
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>
