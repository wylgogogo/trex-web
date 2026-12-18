<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Copy,
  Eye,
  RefreshCw,
  Search,
  Sliders,
  Square,
  TerminalSquare,
} from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useTrexDraftStore } from '../stores/trexDraft'
import { useToast } from '../composables/useToast'
import PixelBar from '../components/PixelBar.vue'
import type {
  LiveStats,
  StatsHistoryPoint,
  TaskDetailResponse,
  TaskListResponse,
  TrexTask,
} from '../types'

const router = useRouter()
const auth = useAuthStore()
const trexDraft = useTrexDraftStore()
const { toast } = useToast()

// 列表视图状态
const scope = ref<'all' | 'running' | 'history'>('all')
const statusFilter = ref('all')
const modeFilter = ref('all')
const keyword = ref('')
const onlyMine = ref(false)
const page = ref(1)
const pageSize = ref(12)

const runningTasks = ref<TrexTask[]>([])
const tasks = ref<TrexTask[]>([])
const runningCount = ref(0)
const historyCount = ref(0)
const totalCount = ref(0)
const totalPages = ref(1)
const listLoading = ref(false)

// 详情视图状态
const selectedTaskId = ref<number | null>(null)
const detailTask = ref<TrexTask | null>(null)
const detailLiveStats = ref<LiveStats | null>(null)
const detailLiveStatsError = ref<string | null>(null)
const detailHistory = ref<StatsHistoryPoint[]>([])
const detailLogs = ref<string[]>([])
const detailCanStop = ref(false)
const showDetailLogs = ref(false)
const stoppingId = ref<number | null>(null)

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null
let pollTimer: number | undefined

const PARAM_LABELS: Record<string, string> = {
  mode: '打流模式',
  config_file: '流量模板',
  duration: '持续时间 (秒)',
  multiplier: '速率倍率',
  stl_rate_mode: 'STL 速率单位',
  stl_rate_value: 'STL 速率值',
  astf_cps: '新建速率 (CPS)',
  ip_offset: 'IP 偏移步长',
  client_start_ip: '客户端起始 IP',
  client_end_ip: '客户端结束 IP',
  server_start_ip: '服务端起始 IP',
  server_end_ip: '服务端结束 IP',
  client_ip: '客户端 IP 范围',
  server_ip: '服务端 IP 范围',
  av_num: 'AV 样本数',
  ips_num: 'IPS 样本数',
  cps: '新建速率 (CPS)',
  download_url: '压缩包地址',
  pcap_count: 'PCAP 文件数',
}

const detailParamEntries = computed(() => {
  if (!detailTask.value) return []
  const rp = detailTask.value.run_params || {}
  const entries: Array<{ key: string; label: string; value: string }> = []
  for (const [k, v] of Object.entries(rp)) {
    if (v === null || v === undefined || v === '') continue
    entries.push({
      key: k,
      label: PARAM_LABELS[k] || k,
      value: typeof v === 'object' ? JSON.stringify(v) : String(v),
    })
  }
  return entries
})

function statusText(status: string) {
  if (status === 'running') return '运行中'
  if (status === 'completed') return '已完成'
  if (status === 'stopped') return '已停止'
  if (status === 'failed') return '异常失败'
  return status
}

function formatBps(bps: number) {
  const v = Number(bps || 0)
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)} Gbps`
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)} Mbps`
  if (v >= 1e3) return `${(v / 1e3).toFixed(2)} Kbps`
  return `${v.toFixed(0)} bps`
}

function formatRateCount(val: number, unit: string) {
  const v = Number(val || 0)
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)} M${unit}`
  if (v >= 1e3) return `${(v / 1e3).toFixed(2)} K${unit}`
  return `${v.toFixed(0)} ${unit}`
}

function summarizeRunParams(t: TrexTask): string {
  const rp = t.run_params || {}
  const m = (t.mode || '').toLowerCase()
  const parts: string[] = []
  if (m === 'astf') {
    if (rp.client_start_ip && rp.client_end_ip) parts.push(`C:${rp.client_start_ip}~${rp.client_end_ip}`)
    if (rp.server_start_ip && rp.server_end_ip) parts.push(`S:${rp.server_start_ip}~${rp.server_end_ip}`)
    if (rp.astf_cps) parts.push(`CPS:${rp.astf_cps}`)
  } else if (m === 'replay') {
    const cs = rp.client_start_ip || String(rp.client_ip || '').split(/\s+/)[0]
    const ce = rp.client_end_ip || String(rp.client_ip || '').split(/\s+/)[1]
    const ss = rp.server_start_ip || String(rp.server_ip || '').split(/\s+/)[0]
    const se = rp.server_end_ip || String(rp.server_ip || '').split(/\s+/)[1]
    if (rp.av_num != null || rp.ips_num != null) parts.push(`AV:${rp.av_num ?? 0}/IPS:${rp.ips_num ?? 0}`)
    if (rp.cps) parts.push(`CPS:${rp.cps}`)
    if (cs && ce) parts.push(`C:${cs}~${ce}`)
    if (ss && se) parts.push(`S:${ss}~${se}`)
  } else if (m === 'stl') {
    if (rp.stl_rate_mode && rp.stl_rate_value) parts.push(`${rp.stl_rate_mode}:${rp.stl_rate_value}`)
    else if (t.multiplier != null) parts.push(`倍率:${t.multiplier}`)
    if (rp.client_start_ip) {
      parts.push(rp.client_end_ip && rp.client_end_ip !== rp.client_start_ip ? `C:${rp.client_start_ip}~${rp.client_end_ip}` : `C:${rp.client_start_ip}`)
    }
    if (rp.server_start_ip) {
      parts.push(rp.server_end_ip && rp.server_end_ip !== rp.server_start_ip ? `S:${rp.server_start_ip}~${rp.server_end_ip}` : `S:${rp.server_start_ip}`)
    }
  } else if (m === 're2pcap') {
    if (rp.cps) parts.push(`CPS:${rp.cps}`)
    if (rp.pcap_count) parts.push(`样本:${rp.pcap_count}`)
    if (rp.client_ip) parts.push(`C:${rp.client_ip}`)
  }
  return parts.length ? parts.join(' | ') : '-'
}

async function loadTaskList(silent = false) {
  if (!silent) listLoading.value = true
  try {
    const qs = new URLSearchParams({
      scope: scope.value,
      status: statusFilter.value,
      mode: modeFilter.value,
      keyword: keyword.value.trim(),
      only_mine: onlyMine.value ? 'true' : 'false',
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    const res = await apiJson<TaskListResponse>(`/api/trex/tasks?${qs.toString()}`)
    if (res.success) {
      runningTasks.value = res.running_tasks || []
      tasks.value = res.tasks || []
      runningCount.value = res.running_count || 0
      historyCount.value = res.history_count || 0
      totalCount.value = res.total_count || 0
      totalPages.value = Math.max(1, res.total_pages || 1)
    } else if (!silent) {
      toast.error(res.error || '加载任务列表失败')
    }
  } catch (err: any) {
    if (!silent) toast.error(err.message || '加载任务列表失败')
  } finally {
    if (!silent) listLoading.value = false
  }
}

async function loadTaskDetail(taskId: number, silent = false) {
  try {
    const res = await apiJson<TaskDetailResponse>(`/api/trex/tasks/${taskId}`)
    if (!res.success) {
      if (!silent) toast.error(res.error || '加载任务详情失败')
      return
    }
    detailTask.value = res.task
    detailLiveStats.value = res.live_stats
    detailLiveStatsError.value = res.live_stats_error
    detailLogs.value = res.recent_logs || []
    detailCanStop.value = Boolean(res.can_stop)

    if (Array.isArray(res.stats_history) && res.stats_history.length > 0) {
      detailHistory.value = res.stats_history
    } else if (res.live_stats) {
      const nowLabel = new Date().toLocaleTimeString('zh-CN', { hour12: false })
      const lastPt = detailHistory.value[detailHistory.value.length - 1]
      if (!lastPt || lastPt.time !== nowLabel) {
        detailHistory.value.push({
          time: nowLabel,
          ts: Date.now() / 1000,
          tx_bps: res.live_stats.tx_bps || 0,
          tx_bps_l1: res.live_stats.tx_bps_l1 || res.live_stats.tx_bps || 0,
          rx_bps: res.live_stats.rx_bps || 0,
          rx_bps_l1: res.live_stats.rx_bps_l1 || res.live_stats.rx_bps || 0,
          tx_pps: res.live_stats.tx_pps || 0,
          rx_pps: res.live_stats.rx_pps || 0,
          tx_cps: res.live_stats.tx_cps || 0,
          drop_rate_bps: res.live_stats.drop_rate_bps || 0,
          cpu_util: res.live_stats.cpu_util || 0,
          active_flows: res.live_stats.active_flows || 0,
          queue_full: res.live_stats.queue_full || 0,
        })
        if (detailHistory.value.length > 120) detailHistory.value.shift()
      }
    }

    await nextTick()
    updateDetailChart()
  } catch (err: any) {
    if (!silent) toast.error(err.message || '获取任务详情失败')
  }
}

function updateDetailChart() {
  if (!chartRef.value) return
  if (!chartInstance) {
    chartInstance = echarts.init(chartRef.value)
  }
  const pts = detailHistory.value
  chartInstance.setOption({
    backgroundColor: '#0A0E14',
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#11161F',
      borderColor: '#29D9FF',
      borderWidth: 2,
      textStyle: { color: '#E6EDF3', fontFamily: '"Segoe UI", "Microsoft YaHei", "JetBrains Mono", sans-serif', fontSize: 12 },
      extraCssText: 'border-radius: 0; box-shadow: 4px 4px 0 #05070A;',
    },
    legend: {
      data: ['发送带宽 (Mbps)', '接收带宽 (Mbps)', '发送包率 (Kpps)', '接收包率 (Kpps)'],
      textStyle: { color: '#CBD5E1', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 11 },
      top: 4,
      left: 'center',
      itemGap: 10,
    },
    grid: { left: 62, right: 62, top: 72, bottom: 28 },
    xAxis: {
      type: 'category',
      data: pts.map((d) => d.time),
      axisLine: { lineStyle: { color: '#303B4C', width: 2 } },
      axisLabel: { color: '#CBD5E1', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 12 },
    },
    yAxis: [
      {
        type: 'value',
        name: 'Mbps',
        nameGap: 10,
        nameTextStyle: { color: '#29D9FF', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 12, fontWeight: 600 },
        splitLine: { lineStyle: { color: '#232C3A', type: 'dashed' } },
        axisLabel: { color: '#E6EDF3', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 12, fontWeight: 500 },
      },
      {
        type: 'value',
        name: 'Kpps',
        nameGap: 10,
        nameTextStyle: { color: '#FFD166', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 12, fontWeight: 600 },
        splitLine: { show: false },
        axisLabel: { color: '#E6EDF3', fontFamily: '"Segoe UI", "Microsoft YaHei", sans-serif', fontSize: 12, fontWeight: 500 },
      },
    ],
    series: [
      { name: '发送带宽 (Mbps)', type: 'line', smooth: false, step: 'end', showSymbol: true, symbol: 'rect', symbolSize: 5, data: pts.map((d) => Number(((d.tx_bps_l1 || d.tx_bps || 0) / 1e6).toFixed(2))), itemStyle: { color: '#29D9FF' }, lineStyle: { width: 2 } },
      { name: '接收带宽 (Mbps)', type: 'line', smooth: false, step: 'end', showSymbol: true, symbol: 'rect', symbolSize: 5, data: pts.map((d) => Number(((d.rx_bps_l1 || d.rx_bps || 0) / 1e6).toFixed(2))), itemStyle: { color: '#39FF88' }, lineStyle: { width: 2 } },
      { name: '发送包率 (Kpps)', type: 'line', smooth: false, showSymbol: false, yAxisIndex: 1, data: pts.map((d) => Number(((d.tx_pps || 0) / 1e3).toFixed(2))), itemStyle: { color: '#FFD166' }, lineStyle: { width: 2, type: 'dashed' } },
      { name: '接收包率 (Kpps)', type: 'line', smooth: false, showSymbol: false, yAxisIndex: 1, data: pts.map((d) => Number(((d.rx_pps || 0) / 1e3).toFixed(2))), itemStyle: { color: '#FF4D6D' }, lineStyle: { width: 2, type: 'dashed' } },
    ],
  })
}

async function openDetail(taskId: number) {
  selectedTaskId.value = taskId
  detailHistory.value = []
  detailLiveStats.value = null
  detailLogs.value = []
  showDetailLogs.value = false
  await loadTaskDetail(taskId)
  schedulePoll()
}

function closeDetail() {
  selectedTaskId.value = null
  detailTask.value = null
  chartInstance?.dispose()
  chartInstance = null
  loadTaskList()
  schedulePoll()
}

async function stopTask(taskId: number) {
  stoppingId.value = taskId
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>(`/api/trex/tasks/${taskId}/stop`, {
      method: 'POST',
    })
    if (res.success) {
      toast.success(res.message || `已停止任务 #${taskId}`)
      if (selectedTaskId.value === taskId) {
        await loadTaskDetail(taskId, true)
      }
      await loadTaskList(true)
    } else {
      toast.error(res.error || '停止任务失败')
    }
  } catch (err: any) {
    toast.error(err.message || '停止请求失败')
  } finally {
    stoppingId.value = null
  }
}

function copyTaskToControl(task: TrexTask) {
  trexDraft.setDraft(task)
  router.push('/trex')
}

function switchScope(next: 'all' | 'running' | 'history') {
  scope.value = next
  if (next === 'running') statusFilter.value = 'all'
  page.value = 1
  loadTaskList()
}

function applyFilters() {
  page.value = 1
  loadTaskList()
}

function schedulePoll() {
  if (pollTimer) clearTimeout(pollTimer)
  if (selectedTaskId.value !== null) {
    const isRunning = detailTask.value?.status === 'running'
    pollTimer = window.setTimeout(async () => {
      if (selectedTaskId.value !== null) {
        await loadTaskDetail(selectedTaskId.value, true)
        schedulePoll()
      }
    }, isRunning ? 2000 : 8000)
  } else {
    pollTimer = window.setTimeout(async () => {
      await loadTaskList(true)
      schedulePoll()
    }, runningCount.value > 0 ? 3000 : 6000)
  }
}

function handleResize() {
  chartInstance?.resize()
}

watch(onlyMine, () => {
  page.value = 1
  loadTaskList()
})

onMounted(async () => {
  await loadTaskList()
  schedulePoll()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  if (pollTimer) clearTimeout(pollTimer)
  window.removeEventListener('resize', handleResize)
  chartInstance?.dispose()
})
</script>

<template>
  <div class="space-y-5">
    <!-- ========== 详情视图：实时/历史图表 + 停止 + 复制参数 ========== -->
    <template v-if="selectedTaskId !== null && detailTask">
      <div class="px-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-3">
          <button type="button" @click="closeDetail" class="px-btn px-3 py-1.5 text-xs">
            <ArrowLeft class="w-3.5 h-3.5 px-icon" />
            [ 返回任务列表 ]
          </button>
          <span class="font-mono text-sm font-bold text-[#E6EDF3]">
            任务 #{{ detailTask.id }}
          </span>
          <span class="px-tag px-tag-cyan uppercase">{{ detailTask.mode }}</span>
          <span
            class="px-tag"
            :class="{
              'px-tag-green': detailTask.status === 'running',
              'px-tag-cyan': detailTask.status === 'completed',
              '': detailTask.status === 'stopped',
              'px-tag-red': detailTask.status === 'failed',
            }"
          >
            <span
              class="px-led"
              :class="{
                'px-led-green px-blink': detailTask.status === 'running',
                'px-led-cyan': detailTask.status === 'completed',
                'px-led-off': detailTask.status === 'stopped',
                'px-led-red': detailTask.status === 'failed',
              }"
            />
            {{ statusText(detailTask.status) }}
          </span>
          <span class="text-xs font-mono text-[#8B9BB4]">
            模板: <strong class="text-[#E6EDF3]">{{ detailTask.config_file }}</strong>
            · 操作员: <strong class="text-[#29D9FF]">{{ detailTask.username }}</strong>
            · PID: {{ detailTask.pid }}
          </span>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <button type="button" @click="copyTaskToControl(detailTask)" class="px-btn px-btn-cyan px-3 py-1.5 text-xs">
            <Copy class="w-3.5 h-3.5 px-icon" />
            [ 复制到打流控制 ]
          </button>
          <button
            v-if="detailCanStop"
            type="button"
            :disabled="stoppingId === detailTask.id"
            @click="stopTask(detailTask.id)"
            class="px-btn px-btn-red px-3 py-1.5 text-xs"
          >
            <Square class="w-3.5 h-3.5 px-icon" />
            {{ stoppingId === detailTask.id ? '[ 停止中... ]' : '[ 停止任务 ]' }}
          </button>
        </div>
      </div>

      <div
        v-if="detailTask.error_message"
        class="p-4 border-2 bg-[#3D1420] border-[#FF4D6D] text-[#FFD1D9] space-y-1 shadow-[4px_4px_0_#05070A]"
      >
        <div class="flex items-center gap-2 text-xs font-mono font-bold text-[#FF4D6D]">
          <AlertCircle class="w-4 h-4 px-icon" />
          [ 异常退出诊断 ]
        </div>
        <div class="text-xs font-mono text-[#E6EDF3]">{{ detailTask.error_message }}</div>
      </div>

      <!-- 遥测仪表卡 + ECharts 图表 -->
      <div class="px-card">
        <div class="px-card-head">
          <span class="px-section-title flex items-center gap-2">
            <Activity class="w-4 h-4 px-icon" />
            [ 实时流量监控与曲线 // #{{ detailTask.id }} ]
          </span>
          <span class="text-[11px] font-mono text-[#8B9BB4]">
            {{ detailTask.status === 'running' ? (detailLiveStatsError || '每 2 秒自动刷新') : `状态: ${statusText(detailTask.status)}` }}
          </span>
        </div>

        <div class="p-5 space-y-4">
          <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ 总发送带宽 (L1) ]</div>
              <div class="mt-1 text-base px-num-font font-bold text-[#29D9FF]">
                {{ formatBps(detailLiveStats?.tx_bps_l1 || detailLiveStats?.tx_bps || 0) }}
              </div>
            </div>
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ 总接收带宽 (L1) ]</div>
              <div class="mt-1 text-base px-num-font font-bold text-[#39FF88]">
                {{ formatBps(detailLiveStats?.rx_bps_l1 || detailLiveStats?.rx_bps || 0) }}
              </div>
            </div>
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ 收发包速率 (PPS) ]</div>
              <div class="mt-1 text-xs px-num-font font-bold text-[#FFD166]">
                {{ formatRateCount(detailLiveStats?.tx_pps || 0, 'pps') }} / {{ formatRateCount(detailLiveStats?.rx_pps || 0, 'pps') }}
              </div>
            </div>
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ 新建速率 / 活跃流 ]</div>
              <div class="mt-1 text-xs px-num-font font-bold text-[#E6EDF3]">
                {{ formatRateCount(detailLiveStats?.tx_cps || 0, 'cps') }} · {{ detailLiveStats?.active_flows || 0 }}
              </div>
            </div>
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ 丢包速率 ]</div>
              <div class="mt-1 text-xs px-num-font font-bold" :class="(detailLiveStats?.drop_rate_bps || 0) > 0 ? 'text-[#FF4D6D]' : 'text-[#E6EDF3]'">
                {{ formatBps(detailLiveStats?.drop_rate_bps || 0) }}
              </div>
            </div>
            <div class="px-inset p-3">
              <div class="text-[11px] font-mono text-[#9FB0C7]">[ CPU / 队列满 ]</div>
              <div class="mt-1.5">
                <PixelBar
                  :percent="detailLiveStats?.cpu_util || 0"
                  :segments="6"
                  :tone="(detailLiveStats?.cpu_util || 0) > 80 ? 'red' : (detailLiveStats?.cpu_util || 0) > 50 ? 'yellow' : 'green'"
                  :label="`${(detailLiveStats?.cpu_util || 0).toFixed(1)}% · Q:${detailLiveStats?.queue_full || 0}`"
                />
              </div>
            </div>
          </div>

          <div class="px-inset p-2">
            <div v-if="detailHistory.length === 0 && !detailLiveStats" class="h-64 flex items-center justify-center text-xs font-mono text-[#8B9BB4]">
              {{ detailTask.status === 'running' ? '> 正在等待 t-rex-64 上报首帧流量统计数据_' : '> 该历史任务暂无内存保留曲线（参数仍可直接复制到打流控制）_' }}
            </div>
            <div v-else ref="chartRef" class="w-full h-72" />
          </div>

          <!-- 单口收发对比表 -->
          <div v-if="detailLiveStats?.ports?.length" class="overflow-x-auto border-2 border-[#232C3A]">
            <table class="px-table">
              <thead>
                <tr>
                  <th>端口</th>
                  <th>链路</th>
                  <th>发送带宽</th>
                  <th>接收带宽</th>
                  <th>发包数</th>
                  <th>收包数</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in detailLiveStats.ports" :key="p.port_id">
                  <td class="text-[#29D9FF] font-bold">端口 {{ p.port_id }}</td>
                  <td>{{ p.link || p.status || '-' }}</td>
                  <td class="px-num-font text-[#29D9FF]">{{ formatBps(p.tx_bps_l1 || p.tx_bps) }}</td>
                  <td class="px-num-font text-[#39FF88]">{{ formatBps(p.rx_bps_l1 || p.rx_bps) }}</td>
                  <td class="px-num-font">{{ p.opackets }}</td>
                  <td class="px-num-font">{{ p.ipackets }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- 打流配置参数详情 -->
      <div class="px-card">
        <div class="px-card-head">
          <span class="px-section-title flex items-center gap-2">
            <Sliders class="w-4 h-4 px-icon" />
            [ 本次打流参数快照 ]
          </span>
          <span class="text-[11px] font-mono text-[#8B9BB4]">启动时间: {{ detailTask.start_time }}</span>
        </div>
        <div class="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          <div v-for="item in detailParamEntries" :key="item.key" class="px-inset p-3">
            <div class="text-[11px] font-mono text-[#8B9BB4]">{{ item.label }}</div>
            <div class="mt-1 px-data-font font-bold text-[#E6EDF3] break-all">{{ item.value }}</div>
          </div>
        </div>
      </div>

      <!-- 运行日志 -->
      <div class="px-card">
        <button
          type="button"
          @click="showDetailLogs = !showDetailLogs"
          class="w-full px-card-head cursor-pointer hover:bg-[#1C2330] transition-colors"
        >
          <span class="px-section-title flex items-center gap-2">
            <TerminalSquare class="w-4 h-4 px-icon" />
            [ 运行日志 // 最近 {{ detailLogs.length }} 行 ]
          </span>
          <ChevronUp v-if="showDetailLogs" class="w-4 h-4 text-[#29D9FF] px-icon" />
          <ChevronDown v-else class="w-4 h-4 text-[#29D9FF] px-icon" />
        </button>
        <pre
          v-if="showDetailLogs"
          class="m-4 px-inset p-3 text-[11px] font-mono text-[#39FF88]/90 overflow-auto max-h-60 whitespace-pre-wrap"
        >{{ detailLogs.length ? detailLogs.join('\n') : '> 暂无运行输出日志_' }}</pre>
      </div>
    </template>

    <!-- ========== 列表视图：当前任务卡片 + 历史任务筛选列表 ========== -->
    <template v-else>
      <!-- 顶部统计 Tab + 筛选工具条 -->
      <div class="px-card p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex flex-wrap items-center gap-2 text-xs font-mono">
            <button
              type="button"
              @click="switchScope('all')"
              class="px-btn px-3 py-1.5"
              :class="scope === 'all' ? 'px-btn-cyan' : ''"
            >
              [ 全部任务 {{ runningCount + historyCount }} ]
            </button>
            <button
              type="button"
              @click="switchScope('running')"
              class="px-btn px-3 py-1.5"
              :class="scope === 'running' ? 'px-btn-green-solid' : ''"
            >
              <span class="px-led px-led-green" :class="runningCount > 0 ? 'px-blink' : ''" />
              [ 当前任务 {{ runningCount }} ]
            </button>
            <button
              type="button"
              @click="switchScope('history')"
              class="px-btn px-3 py-1.5"
              :class="scope === 'history' ? 'px-btn-cyan' : ''"
            >
              [ 历史任务 {{ historyCount }} ]
            </button>
          </div>

          <div class="flex flex-wrap items-center gap-2 text-xs">
            <label v-if="auth.isAdmin" class="inline-flex items-center gap-1.5 px-tag cursor-pointer select-none">
              <input v-model="onlyMine" type="checkbox" class="accent-[#39FF88]" />
              <span>仅看我的任务</span>
            </label>
            <button type="button" @click="loadTaskList()" class="px-btn px-3 py-1.5 text-xs">
              <RefreshCw class="w-3.5 h-3.5 px-icon" :class="listLoading ? 'animate-spin' : ''" />
              [ 刷新 ]
            </button>
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
          <select v-model="modeFilter" @change="applyFilters()" class="px-select px-3 py-2">
            <option value="all">全部模式</option>
            <option value="stl">STL</option>
            <option value="astf">ASTF</option>
            <option value="replay">REPLAY</option>
            <option value="re2pcap">RE2PCAP</option>
          </select>

          <select v-model="statusFilter" :disabled="scope === 'running'" @change="applyFilters()" class="px-select px-3 py-2 disabled:opacity-50">
            <option value="all">全部状态</option>
            <option value="running">运行中</option>
            <option value="completed">已完成</option>
            <option value="stopped">已停止</option>
            <option value="failed">异常失败</option>
          </select>

          <div class="sm:col-span-2 flex gap-2">
            <div class="relative flex-1">
              <input
                v-model="keyword"
                type="text"
                placeholder="搜索编号 / 模板 / IP / 用户名_"
                @keyup.enter="applyFilters()"
                class="px-input w-full px-3 py-2 text-xs"
              />
            </div>
            <button type="button" @click="applyFilters()" class="px-btn px-btn-cyan px-3 py-2 text-xs shrink-0">
              <Search class="w-3.5 h-3.5 px-icon" />
              [ 筛选 ]
            </button>
          </div>
        </div>
      </div>

      <!-- 当前运行中任务（点击卡片进入监控详情） -->
      <div v-if="scope !== 'history'" class="px-card">
        <div class="px-card-head">
          <span class="px-section-title flex items-center gap-2">
            <Activity class="w-4 h-4 px-icon text-[#39FF88]" />
            [ 当前运行中任务 ({{ runningTasks.length }}) // 点击查看图表详情 ]
          </span>
          <span class="text-[11px] font-mono text-[#8B9BB4]">支持实时图表、停止与参数复制</span>
        </div>

        <div class="p-4">
          <div v-if="runningTasks.length === 0" class="px-inset p-6 text-center text-xs font-mono text-[#8B9BB4]">
            &gt; 当前没有正在运行的打流任务_
          </div>

          <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div
              v-for="rt in runningTasks"
              :key="rt.id"
              @click="openDetail(rt.id)"
              class="px-inset p-4 border-[#39FF88]! cursor-pointer hover:bg-[#132029] transition-colors space-y-3"
            >
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <span class="px-tag px-tag-green">
                    <span class="px-led px-led-green px-blink" />
                    运行中
                  </span>
                  <span class="font-mono text-xs font-bold text-[#E6EDF3]">#{{ rt.id }}</span>
                  <span class="px-tag px-tag-cyan uppercase">{{ rt.mode }}</span>
                  <span class="text-xs font-mono text-[#E6EDF3] truncate">{{ rt.config_file }}</span>
                </div>
                <span class="text-[11px] font-mono text-[#8B9BB4]">{{ rt.username }} · PID {{ rt.pid }}</span>
              </div>

              <div class="grid grid-cols-4 gap-2 text-xs">
                <div class="bg-[#0A0E14] border border-[#232C3A] p-2">
                  <div class="text-[10px] font-mono text-[#8B9BB4]">发送带宽</div>
                  <div class="px-num-font font-bold text-[#29D9FF] mt-0.5">{{ formatBps(rt.live_stats?.tx_bps_l1 || rt.live_stats?.tx_bps || 0) }}</div>
                </div>
                <div class="bg-[#0A0E14] border border-[#232C3A] p-2">
                  <div class="text-[10px] font-mono text-[#8B9BB4]">接收带宽</div>
                  <div class="px-num-font font-bold text-[#39FF88] mt-0.5">{{ formatBps(rt.live_stats?.rx_bps_l1 || rt.live_stats?.rx_bps || 0) }}</div>
                </div>
                <div class="bg-[#0A0E14] border border-[#232C3A] p-2">
                  <div class="text-[10px] font-mono text-[#8B9BB4]">丢包速率</div>
                  <div class="px-num-font font-bold mt-0.5" :class="(rt.live_stats?.drop_rate_bps || 0) > 0 ? 'text-[#FF4D6D]' : 'text-[#E6EDF3]'">
                    {{ formatBps(rt.live_stats?.drop_rate_bps || 0) }}
                  </div>
                </div>
                <div class="bg-[#0A0E14] border border-[#232C3A] p-2">
                  <div class="text-[10px] font-mono text-[#8B9BB4]">CPU</div>
                  <div class="px-num-font font-bold text-[#FFD166] mt-0.5">{{ (rt.live_stats?.cpu_util || 0).toFixed(1) }}%</div>
                </div>
              </div>

              <div class="text-[11px] font-mono text-[#9FB0C7] truncate" :title="summarizeRunParams(rt)">
                &gt; {{ summarizeRunParams(rt) }}
              </div>

              <div class="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#232C3A]">
                <span class="text-[11px] font-mono text-[#8B9BB4]">启动: {{ rt.start_time }}</span>
                <div class="flex items-center gap-2">
                  <button
                    type="button"
                    @click.stop="openDetail(rt.id)"
                    class="px-btn px-btn-cyan px-2.5 py-1 text-[11px]"
                  >
                    <Eye class="w-3 h-3 px-icon" /> [ 详情图表 ]
                  </button>
                  <button
                    type="button"
                    @click.stop="copyTaskToControl(rt)"
                    class="px-btn px-2.5 py-1 text-[11px]"
                  >
                    <Copy class="w-3 h-3 px-icon" /> [ 复制 ]
                  </button>
                  <button
                    type="button"
                    :disabled="stoppingId === rt.id"
                    @click.stop="stopTask(rt.id)"
                    class="px-btn px-btn-red px-2.5 py-1 text-[11px]"
                  >
                    <Square class="w-3 h-3 px-icon" /> [ 停止 ]
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 历史任务 / 筛选列表 -->
      <div class="px-card min-w-0 overflow-hidden">
        <div class="px-card-head">
          <span class="px-section-title">
            [ {{ scope === 'running' ? '当前任务清单' : scope === 'history' ? '历史任务记录' : '全部任务记录' }} ({{ totalCount }}) ]
          </span>
          <span class="text-[11px] font-mono text-[#8B9BB4]">点击「复制」将参数直接带入 TRex 打流控制</span>
        </div>

        <div class="overflow-x-auto">
          <table class="px-table text-[11px]! [&_th]:px-2.5! [&_td]:px-2.5! [&_th]:py-2! [&_td]:py-2!">
            <thead>
              <tr>
                <th>编号</th>
                <th>用户</th>
                <th>模式</th>
                <th>配置文件</th>
                <th>关键参数</th>
                <th>时长</th>
                <th>状态</th>
                <th>启动时间 / 异常</th>
                <th class="text-right!">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="tasks.length === 0">
                <td colspan="9" class="text-center py-6 text-[#8B9BB4] font-mono">&gt; 暂无符合条件的任务记录_</td>
              </tr>
              <tr v-for="t in tasks" :key="t.id">
                <td class="text-[#8B9BB4] whitespace-nowrap">#{{ String(t.id).padStart(2, '0') }}</td>
                <td class="font-bold whitespace-nowrap">{{ t.username }}</td>
                <td class="uppercase text-[#29D9FF] whitespace-nowrap">{{ t.mode }}</td>
                <td class="max-w-[140px] truncate" :title="t.config_file">{{ t.config_file }}</td>
                <td class="max-w-[260px] truncate px-data-font text-[#CBD5E1]" :title="summarizeRunParams(t)">
                  {{ summarizeRunParams(t) }}
                </td>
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
                <td class="max-w-[180px]">
                  <div class="text-[#8B9BB4] whitespace-nowrap">{{ t.start_time }}</div>
                  <div v-if="t.error_message" class="text-[#FF4D6D] text-[10px] mt-0.5 truncate" :title="t.error_message">
                    {{ t.error_message }}
                  </div>
                </td>
                <td class="text-right whitespace-nowrap space-x-1.5">
                  <button
                    type="button"
                    @click="openDetail(t.id)"
                    class="px-btn px-2 py-1 text-[11px]"
                    title="查看图表与参数详情"
                  >
                    <Eye class="w-3 h-3 px-icon" /> [ 详情 ]
                  </button>
                  <button
                    type="button"
                    @click="copyTaskToControl(t)"
                    class="px-btn px-btn-cyan px-2 py-1 text-[11px]"
                    title="复制参数到打流控制"
                  >
                    <Copy class="w-3 h-3 px-icon" /> [ 复制 ]
                  </button>
                  <button
                    v-if="t.status === 'running'"
                    type="button"
                    :disabled="stoppingId === t.id"
                    @click="stopTask(t.id)"
                    class="px-btn px-btn-red px-2 py-1 text-[11px]"
                  >
                    <Square class="w-3 h-3 px-icon" /> [ 停止 ]
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="flex items-center justify-between text-xs font-mono text-[#8B9BB4]">
        <span>第 {{ page }} / {{ totalPages }} 页 · 共 {{ totalCount }} 条</span>
        <div class="space-x-2">
          <button :disabled="page <= 1" @click="page--; loadTaskList()" class="px-btn px-3 py-1.5 text-xs">[ 上一页 ]</button>
          <button :disabled="page >= totalPages" @click="page++; loadTaskList()" class="px-btn px-3 py-1.5 text-xs">[ 下一页 ]</button>
        </div>
      </div>
    </template>
  </div>
</template>
