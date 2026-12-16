<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

const props = withDefaults(defineProps<{
  text?: string
  blocks?: number
}>(), {
  text: '系统加载中...',
  blocks: 10,
})

const step = ref(0)
let timer: number | undefined

onMounted(() => {
  timer = window.setInterval(() => {
    step.value = (step.value + 1) % (props.blocks + 1)
  }, 160)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div class="inline-flex flex-col items-center gap-2 font-mono">
    <div class="text-xs font-mono text-[#29D9FF] tracking-wider">{{ text }}</div>
    <div class="flex items-center gap-1 px-2 py-1.5 bg-[#0A0E14] border-2 border-[#303B4C] shadow-[3px_3px_0_#05070A]">
      <span
        v-for="i in blocks"
        :key="i"
        class="w-3 h-3.5 inline-block"
        :class="i <= step ? 'bg-[#39FF88]' : 'bg-[#232C3A]'"
      />
    </div>
  </div>
</template>
