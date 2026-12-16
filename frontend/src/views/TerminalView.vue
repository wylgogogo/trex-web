<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import { io, type Socket } from 'socket.io-client'

const term1Ref = ref<HTMLDivElement | null>(null)
const term2Ref = ref<HTMLDivElement | null>(null)
const connState = ref<'connecting' | 'connected' | 'error'>('connecting')
const connInfo = ref('正在连接本地终端会话...')

let socket: Socket | null = null
let term1: Terminal | null = null
let term2: Terminal | null = null
let fit1: FitAddon | null = null
let fit2: FitAddon | null = null

function handleResize() {
  fit1?.fit()
  fit2?.fit()
}

onMounted(() => {
  const opts = {
    cursorBlink: true,
    fontSize: 13,
    fontFamily: '"JetBrains Mono", Menlo, Consolas, monospace',
    theme: {
      background: '#0A0E14',
      foreground: '#E6EDF3',
      cursor: '#39FF88',
      selectionBackground: 'rgba(41, 217, 255, 0.28)',
    },
  }

  term1 = new Terminal(opts)
  term2 = new Terminal(opts)
  fit1 = new FitAddon()
  fit2 = new FitAddon()
  term1.loadAddon(fit1)
  term2.loadAddon(fit2)

  if (term1Ref.value) {
    term1.open(term1Ref.value)
    fit1.fit()
  }
  if (term2Ref.value) {
    term2.open(term2Ref.value)
    fit2.fit()
  }

  socket = io({ path: '/socket.io', transports: ['websocket', 'polling'] })

  socket.on('connect', () => {
    connState.value = 'connecting'
    connInfo.value = 'WebSocket 已建立，正在初始化 Shell...'
  })

  socket.on('connection_success', (data: any) => {
    connState.value = 'connected'
    connInfo.value = `已连接 (${data.username} · ${data.user_dir})`
    handleResize()
  })

  socket.on('connection_error', (data: any) => {
    connState.value = 'error'
    connInfo.value = data?.message || '连接错误'
  })

  socket.on('auth_required', () => {
    connState.value = 'error'
    connInfo.value = '登录会话失效，请重新登录'
  })

  socket.on('output1', (data: string) => term1?.write(data))
  socket.on('output2', (data: string) => term2?.write(data))

  term1.onData((data) => socket?.emit('input1', data))
  term2.onData((data) => socket?.emit('input2', data))

  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  socket?.disconnect()
  term1?.dispose()
  term2?.dispose()
})
</script>

<template>
  <div class="space-y-4">
    <div class="px-card px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
      <div class="flex items-center gap-2.5">
        <span
          class="px-led"
          :class="connState === 'connected' ? 'px-led-green px-blink' : connState === 'error' ? 'px-led-red' : 'px-led-yellow px-blink'"
        />
        <span class="text-[#E6EDF3]">{{ connInfo }}</span>
      </div>
      <span class="px-tag px-tag-cyan">双终端会话</span>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div class="px-card">
        <div class="px-card-head">
          <span class="px-section-title text-[#39FF88]!">[ 终端窗口 01 ]</span>
          <span class="px-tag px-tag-green">已就绪</span>
        </div>
        <div class="p-2.5 bg-[#0A0E14]">
          <div ref="term1Ref" class="h-[540px] w-full" />
        </div>
      </div>

      <div class="px-card">
        <div class="px-card-head">
          <span class="px-section-title text-[#29D9FF]!">[ 终端窗口 02 ]</span>
          <span class="px-tag px-tag-cyan">已就绪</span>
        </div>
        <div class="p-2.5 bg-[#0A0E14]">
          <div ref="term2Ref" class="h-[540px] w-full" />
        </div>
      </div>
    </div>
  </div>
</template>
