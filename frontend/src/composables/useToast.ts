import { ref } from 'vue'

export interface ToastAction {
  label: string
  to?: string
  onClick?: () => void
}

export interface ToastItem {
  id: number
  type: 'success' | 'error' | 'warning' | 'info'
  text: string
  steps?: string[]
  action?: ToastAction
  duration: number
}

export interface ToastOptions {
  duration?: number
  steps?: string[]
  action?: ToastAction
}

const toasts = ref<ToastItem[]>([])
const timers = new Map<number, number>()
let nextId = 1

function clearTimer(id: number) {
  const tid = timers.get(id)
  if (tid !== undefined) {
    window.clearTimeout(tid)
    timers.delete(id)
  }
}

function startTimer(id: number, duration: number) {
  clearTimer(id)
  if (duration > 0) {
    const tid = window.setTimeout(() => {
      dismissToast(id)
    }, duration)
    timers.set(id, tid)
  }
}

export function dismissToast(id: number) {
  clearTimer(id)
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

export function pauseToast(id: number) {
  clearTimer(id)
}

export function resumeToast(id: number) {
  const item = toasts.value.find((t) => t.id === id)
  if (item && item.duration > 0) {
    startTimer(id, Math.min(item.duration, 1500))
  }
}

export function showToast(
  type: ToastItem['type'],
  text: string,
  options: ToastOptions = {}
) {
  const id = nextId++
  const duration = options.duration ?? 3000
  const item: ToastItem = {
    id,
    type,
    text,
    steps: options.steps,
    action: options.action,
    duration,
  }
  if (toasts.value.length >= 5) {
    const oldest = toasts.value[0]
    if (oldest) dismissToast(oldest.id)
  }
  toasts.value.push(item)
  startTimer(id, duration)
  return id
}

export function useToast() {
  return {
    toasts,
    showToast,
    dismissToast,
    pauseToast,
    resumeToast,
    toast: {
      success: (text: string, opts?: ToastOptions) => showToast('success', text, opts),
      error: (text: string, opts?: ToastOptions) => showToast('error', text, opts),
      warning: (text: string, opts?: ToastOptions) => showToast('warning', text, opts),
      info: (text: string, opts?: ToastOptions) => showToast('info', text, opts),
    },
  }
}
