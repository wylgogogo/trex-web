<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { RefreshCw, Square } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useToast } from '../composables/useToast'
import type { TrexTask } from '../types'

const { toast } = useToast()

const tasks = ref<TrexTask[]>([])
const runningCount = ref(0)
const totalCount = ref(0)
const totalPages = ref(1)
const page = ref(1)
const pageSize = ref(10)
const statusFilter = ref('all')
let timer: number | undefined

async function loadTasks() {
  try {
    const res = await apiJson<any>(
      `/trex/admin/tasks?page=${page.value}&page_size=${pageSize.value}&status=${encodeURIComponent(statusFilter.value)}`
    )
    if (res.success) {
      tasks.value = res.tasks || []
      runningCount.value = res.running_count || 0
      totalCount.value = res.total_count || 0
      totalPages.value = Math.max(1, res.total_pages || 1)
    }
  } catch (err: any) {
    toast.error(err.message || '加载失败')
  }
}

async function stopTask(taskId: number) {
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/trex/admin/stop', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId }),
    })
    if (res.success) {
      toast.success(res.message || '任务已停止')
      await loadTasks()
    } else {
      toast.error(res.error || '停止失败')
    }
  } catch (err: any) {
    toast.error(err.message || '请求失败')
  }
}

function statusText(status: string) {
  if (status === 'running') return '运行中'
  if (status === 'completed') return '已完成'
  if (status === 'stopped') return '已停止'
  if (status === 'failed') return '异常失败'
  return status
}

onMounted(() => {
  loadTasks()
  timer = window.setInterval(loadTasks, 5000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div class="space-y-5">
    <div class="px-card p-4 flex flex-wrap items-center justify-between gap-4">
      <div class="flex flex-wrap items-center gap-3 text-xs font-mono">
        <span class="px-tag px-tag-cyan">任务总数: {{ totalCount }}</span>
        <span class="px-tag px-tag-green">
          <span class="px-led px-led-green px-blink" />
          运行中: {{ runningCount }}
        </span>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <select v-model="statusFilter" @change="page = 1; loadTasks()" class="px-select px-3 py-1.5">
          <option value="all">全部状态</option>
          <option value="running">运行中</option>
          <option value="completed">已完成</option>
          <option value="stopped">已停止</option>
          <option value="failed">异常失败</option>
        </select>
        <button @click="loadTasks" class="px-btn px-3 py-1.5 text-xs">
          <RefreshCw class="w-3.5 h-3.5 px-icon" /> [ 刷新列表 ]
        </button>
      </div>
    </div>

    <div class="px-card min-w-0 overflow-hidden">
      <div class="overflow-x-auto">
        <table class="px-table text-[11px]! [&_th]:px-2.5! [&_td]:px-2.5! [&_th]:py-2! [&_td]:py-2!">
          <thead>
            <tr>
              <th>编号</th>
              <th>用户</th>
              <th>模式</th>
              <th>配置文件</th>
              <th>时长</th>
              <th>状态</th>
              <th>启动时间 / 异常信息</th>
              <th class="text-right!">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in tasks" :key="t.id">
              <td class="text-[#8B9BB4] whitespace-nowrap">#{{ String(t.id).padStart(2, '0') }}</td>
              <td class="font-bold whitespace-nowrap">{{ t.username }}</td>
              <td class="uppercase text-[#29D9FF] whitespace-nowrap">{{ t.mode }}</td>
              <td class="max-w-[150px] truncate" :title="t.config_file">{{ t.config_file }}</td>
              <td class="whitespace-nowrap">{{ t.duration }}s</td>
              <td class="whitespace-nowrap">
                <span
                  class="px-tag"
                  :class="{
                    'px-tag-green': t.status === 'running',
                    'px-tag-cyan': t.status === 'completed',
                    '': t.status === 'stopped',
                    'px-tag-red': t.status === 'failed',
                  }"
                >
                  <span
                    class="px-led"
                    :class="{
                      'px-led-green px-blink': t.status === 'running',
                      'px-led-cyan': t.status === 'completed',
                      'px-led-off': t.status === 'stopped',
                      'px-led-red': t.status === 'failed',
                    }"
                  />
                  {{ statusText(t.status) }}
                </span>
              </td>
              <td class="max-w-[200px]">
                <div class="text-[#8B9BB4] whitespace-nowrap">{{ t.start_time }}</div>
                <div v-if="t.error_message" class="text-[#FF4D6D] text-[10px] mt-0.5 truncate" :title="t.error_message">
                  {{ t.error_message }}
                </div>
              </td>
              <td class="text-right whitespace-nowrap">
                <button
                  v-if="t.status === 'running'"
                  @click="stopTask(t.id)"
                  class="px-btn px-btn-red px-2 py-1 text-[11px]"
                >
                  <Square class="w-3 h-3 px-icon" /> [ 强停 ]
                </button>
                <span v-else class="text-[#4A5B73]">-</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="flex items-center justify-between text-xs font-mono text-[#8B9BB4]">
      <span>第 {{ page }} / {{ totalPages }} 页</span>
      <div class="space-x-2">
        <button :disabled="page <= 1" @click="page--; loadTasks()" class="px-btn px-3 py-1.5 text-xs">[ 上一页 ]</button>
        <button :disabled="page >= totalPages" @click="page++; loadTasks()" class="px-btn px-3 py-1.5 text-xs">[ 下一页 ]</button>
      </div>
    </div>
  </div>
</template>
