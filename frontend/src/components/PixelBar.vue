<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  percent: number
  segments?: number
  tone?: 'green' | 'cyan' | 'yellow' | 'red'
  label?: string
}>(), {
  segments: 12,
  tone: 'green',
  label: '',
})

const clamped = computed(() => Math.max(0, Math.min(100, Number(props.percent || 0))))
const filledCount = computed(() => Math.round((clamped.value / 100) * props.segments))

const fillClass = computed(() => {
  if (props.tone === 'cyan') return 'bg-[#29D9FF]'
  if (props.tone === 'yellow') return 'bg-[#FFD166]'
  if (props.tone === 'red') return 'bg-[#FF4D6D]'
  return 'bg-[#39FF88]'
})
</script>

<template>
  <div class="flex items-center gap-2 text-xs">
    <div class="flex items-center gap-[2px] px-1 py-1 bg-[#0A0E14] border border-[#303B4C]">
      <span
        v-for="idx in segments"
        :key="idx"
        class="w-2 h-3 inline-block"
        :class="idx <= filledCount ? fillClass : 'bg-[#232C3A]'"
      />
    </div>
    <span class="px-num-font text-[#E6EDF3] font-semibold whitespace-nowrap text-[11px]">
      {{ label || `${clamped.toFixed(1)}%` }}
    </span>
  </div>
</template>
