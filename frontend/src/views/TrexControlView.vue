<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import * as echarts from 'echarts'
import {
  Activity,
  AlertCircle,
  Cable,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Play,
  Sliders,
  Square,
  TerminalSquare,
  Zap,
} from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useTrexDraftStore } from '../stores/trexDraft'
import { useToast } from '../composables/useToast'
import PixelBar from '../components/PixelBar.vue'
import type {
  AstfProfileEntry,
  LiveStats,
  NicPort,
  NicsResponse,
  StlProfileEntry,
  TrexTask,
} from '../types'

const auth = useAuthStore()
const trexDraft = useTrexDraftStore()
const { toast } = useToast()

// 快速网口选择（插线即选即绑）
const nicsData = ref<NicsResponse | null>(null)
const quickBinding = ref(false)

// 打流模式与配置
const mode = ref<'stl' | 'astf' | 'replay' | 're2pcap'>('stl')
const stlFiles = ref<StlProfileEntry[]>([])
const astfFiles = ref<AstfProfileEntry[]>([])
const pcapCounts = ref<{ AV: number; IPS: number }>({ AV: 0, IPS: 0 })

const stlForm = reactive({
  config_file: '',
  stl_rate_mode: 'multiplier',
  stl_rate_value: '1',
  client_start_ip: '',
  client_end_ip: '',
  server_start_ip: '',
  server_end_ip: '',
  duration: 60,
})

const astfForm = reactive({
  config_file: '',
  astf_cps: '',
  ip_offset: '',
  client_start_ip: '',
  client_end_ip: '',
  server_start_ip: '',
  server_end_ip: '',
  duration: 60,
})

const replayForm = reactive({
  av_num: 5,
  ips_num: 5,
  cps: 10,
  client_start_ip: '2.13.1.1',
  client_end_ip: '2.13.1.10',
  server_start_ip: '1.13.1.1',
  server_end_ip: '1.13.1.10',
  duration: 60,
})

const re2pcapForm = reactive({
  download_url: '',
  cps: 10,
  server_ip: '1.13.1.1 1.13.1.10',
  client_ip: '2.13.1.1 2.13.1.10',
  duration: 60,
})

// 状态与监控
const currentTask = ref<TrexTask | null>(null)
const lastTask = ref<TrexTask | null>(null)
const liveStats = ref<LiveStats | null>(null)
const liveStatsError = ref<string | null>(null)
const recentLogs = ref<string[]>([])
const showLogs = ref(false)
const starting = ref(false)
const stopping = ref(false)
const startProgress = ref<{ stage: string; message: string; percent?: number } | null>(null)

// ECharts
const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null
const chartHistory = ref<{ time: string; txMbps: number; rxMbps: number; txKpps: number; rxKpps: number }[]>([])

let statusTimer: number | undefined
let progressTimer: number | undefined

const availablePairs = computed(() => {
  if (!nicsData.value) return []
  const seen = new Set<string>()
  const pairs: Array<{ p1: NicPort; p2: NicPort; anyLinkUp: boolean }> = []
  const byName: Record<string, NicPort> = {}
  for (const p of nicsData.value.ports) byName[p.name] = p

  for (const p of nicsData.value.ports) {
    const partner = byName[p.pair]
    if (!partner) continue
    const key = [p.name, partner.name].sort().join('|')
    if (seen.has(key)) continue
    seen.add(key)
    if (p.allocated_by && p.allocated_by !== auth.username) continue
    if (partner.allocated_by && partner.allocated_by !== auth.username) continue
    const [p1, p2] = p.name < partner.name ? [p, partner] : [partner, p]
    pairs.push({
      p1,
      p2,
      anyLinkUp: Boolean(p1.link_up || p2.link_up),
    })
  }
  return pairs
})

const selectedStlMeta = computed(() => stlFiles.value.find((f) => f.value === stlForm.config_file) || null)

const isReadyToSend = computed(() => Boolean(nicsData.value?.user_allocation && auth.cfgExists))

async function fetchNics() {
  try {
    const res = await apiJson<NicsResponse>('/api/nics')
    if (res.success) {
      nicsData.value = res
    }
  } catch {
    // ignore
  }
}

async function quickBindPair(port1: string, port2: string) {
  quickBinding.value = true
  try {
    const res = await apiJson<any>('/api/nics/prepare', {
      method: 'POST',
      body: JSON.stringify({ port1, port2, net_mode: 'l2', options: { cores: 1 } }),
    })
    if (res.success) {
      toast.success(res.message)
      await fetchNics()
      await auth.fetchMe(true)
    } else {
      toast.error(res.error || '快速绑定失败')
    }
  } catch (err: any) {
    toast.error(err.message || '请求失败')
  } finally {
    quickBinding.value = false
  }
}

async function loadModeResources() {
  if (mode.value === 'stl') {
    const res = await apiJson<{ success: boolean; files: StlProfileEntry[] }>('/trex/config-files/stl')
    if (res.success) {
      stlFiles.value = res.files
      if (!stlForm.config_file && res.files.length) {
        const preferred = res.files.find((f) => f.filename === 'udp_1pkt.py') || res.files[0]
        stlForm.config_file = preferred.value
      }
    }
  } else if (mode.value === 'astf') {
    const res = await apiJson<{ success: boolean; files: AstfProfileEntry[] }>('/trex/config-files/astf')
    if (res.success) {
      astfFiles.value = res.files
      if (!astfForm.config_file && res.files.length) {
        astfForm.config_file = res.files[0].value
      }
    }
  } else if (mode.value === 'replay') {
    const res = await apiJson<{ success: boolean; AV: number; IPS: number }>('/pcap_num', { method: 'POST' })
    if (res.success) {
      pcapCounts.value = { AV: res.AV, IPS: res.IPS }
    }
  }
}

watch(mode, () => {
  loadModeResources()
})

let astfLoadSeq = 0
let skipNextAstfAutoload = false

watch(() => astfForm.config_file, async (val) => {
  if (skipNextAstfAutoload) {
    skipNextAstfAutoload = false
    return
  }
  const seq = ++astfLoadSeq
  astfForm.astf_cps = ''
  astfForm.ip_offset = ''
  astfForm.client_start_ip = ''
  astfForm.client_end_ip = ''
  astfForm.server_start_ip = ''
  astfForm.server_end_ip = ''
  if (!val) return
  try {
    const res = await apiJson<any>(`/trex/astf/profile?filename=${encodeURIComponent(val)}`)
    if (seq !== astfLoadSeq) return
    if (res.success && res.metadata) {
      const m = res.metadata
      if (m.astf_cps != null) astfForm.astf_cps = String(m.astf_cps)
      if (m.ip_offset) astfForm.ip_offset = m.ip_offset
      if (m.client_range?.[0]) astfForm.client_start_ip = m.client_range[0]
      if (m.client_range?.[1]) astfForm.client_end_ip = m.client_range[1]
      if (m.server_range?.[0]) astfForm.server_start_ip = m.server_range[0]
      if (m.server_range?.[1]) astfForm.server_end_ip = m.server_range[1]
    }
  } catch {
    // ignore
  }
})

let applyingDraft = false
async function applyDraftTask(task: TrexTask | null) {
  if (!task || applyingDraft) return
  applyingDraft = true
  try {
    const m = (task.mode || 'stl').toLowerCase()
    if (m === 'stl' || m === 'astf' || m === 'replay' || m === 're2pcap') {
      mode.value = m
      await loadModeResources()
    }
    const rp = task.run_params || {}
    const duration = Number(rp.duration ?? task.duration ?? 60)

    if (m === 'stl') {
      stlForm.config_file = String(rp.config_file || task.config_file || stlForm.config_file)
      if (rp.stl_rate_mode) {
        stlForm.stl_rate_mode = String(rp.stl_rate_mode)
        stlForm.stl_rate_value = String(rp.stl_rate_value ?? rp.multiplier ?? task.multiplier ?? '1')
      } else {
        stlForm.stl_rate_mode = 'multiplier'
        stlForm.stl_rate_value = String(rp.multiplier ?? task.multiplier ?? '1')
      }
      stlForm.client_start_ip = rp.client_start_ip != null ? String(rp.client_start_ip) : ''
      stlForm.client_end_ip = rp.client_end_ip != null ? String(rp.client_end_ip) : ''
      stlForm.server_start_ip = rp.server_start_ip != null ? String(rp.server_start_ip) : ''
      stlForm.server_end_ip = rp.server_end_ip != null ? String(rp.server_end_ip) : ''
      stlForm.duration = duration
    } else if (m === 'astf') {
      const cfg = String(rp.config_file || task.config_file || astfForm.config_file)
      astfLoadSeq++
      if (cfg !== astfForm.config_file) {
        skipNextAstfAutoload = true
        astfForm.config_file = cfg
      }
      astfForm.astf_cps = rp.astf_cps != null ? String(rp.astf_cps) : ''
      astfForm.ip_offset = rp.ip_offset != null ? String(rp.ip_offset) : ''
      astfForm.client_start_ip = rp.client_start_ip != null ? String(rp.client_start_ip) : ''
      astfForm.client_end_ip = rp.client_end_ip != null ? String(rp.client_end_ip) : ''
      astfForm.server_start_ip = rp.server_start_ip != null ? String(rp.server_start_ip) : ''
      astfForm.server_end_ip = rp.server_end_ip != null ? String(rp.server_end_ip) : ''
      astfForm.duration = duration
    } else if (m === 'replay') {
      const cParts = String(rp.client_ip || '').trim().split(/\s+/)
      const sParts = String(rp.server_ip || '').trim().split(/\s+/)
      replayForm.av_num = Number(rp.av_num ?? 5)
      replayForm.ips_num = Number(rp.ips_num ?? 5)
      replayForm.cps = Number(rp.cps ?? 10)
      replayForm.client_start_ip = String(rp.client_start_ip || cParts[0] || '2.13.1.1')
      replayForm.client_end_ip = String(rp.client_end_ip || cParts[1] || cParts[0] || '2.13.1.10')
      replayForm.server_start_ip = String(rp.server_start_ip || sParts[0] || '1.13.1.1')
      replayForm.server_end_ip = String(rp.server_end_ip || sParts[1] || sParts[0] || '1.13.1.10')
      replayForm.duration = duration
    } else if (m === 're2pcap') {
      re2pcapForm.download_url = String(rp.download_url || '')
      re2pcapForm.cps = Number(rp.cps ?? 10)
      re2pcapForm.client_ip = String(rp.client_ip || '2.13.1.1 2.13.1.10')
      re2pcapForm.server_ip = String(rp.server_ip || '1.13.1.1 1.13.1.10')
      re2pcapForm.duration = duration
    }
    toast.success(`已复制任务 #${task.id} (${m.toUpperCase()}) 的打流参数`)
  } finally {
    applyingDraft = false
  }
}

watch(() => trexDraft.draft, (val) => {
  if (val) {
    const consumed = trexDraft.consumeDraft()
    if (consumed) applyDraftTask(consumed)
  }
})

async function startTask() {
  if (!isReadyToSend.value) {
    toast.error('请先在上方选择并绑定一组网口')
    return
  }

  let payload: Record<string, any> = { mode: mode.value }
  if (mode.value === 'stl') {
    payload = {
      ...payload,
      config_file: stlForm.config_file,
      stl_rate_mode: stlForm.stl_rate_mode,
      stl_rate_value: stlForm.stl_rate_value,
      multiplier: stlForm.stl_rate_mode === 'multiplier' ? Number(stlForm.stl_rate_value || 1) : 1,
      client_start_ip: stlForm.client_start_ip.trim(),
      client_end_ip: stlForm.client_end_ip.trim(),
      server_start_ip: stlForm.server_start_ip.trim(),
      server_end_ip: stlForm.server_end_ip.trim(),
      duration: Number(stlForm.duration),
    }
  } else if (mode.value === 'astf') {
    payload = { ...payload, ...astfForm, duration: Number(astfForm.duration) }
  } else if (mode.value === 'replay') {
    const cs = replayForm.client_start_ip.trim()
    const ce = replayForm.client_end_ip.trim()
    const ss = replayForm.server_start_ip.trim()
    const se = replayForm.server_end_ip.trim()
    if (!cs || !ce || !ss || !se) {
      toast.error('请完整填写客户端与服务端的起始和结束 IP')
      return
    }
    payload = {
      ...payload,
      av_num: replayForm.av_num,
      ips_num: replayForm.ips_num,
      cps: replayForm.cps,
      client_start_ip: cs,
      client_end_ip: ce,
      server_start_ip: ss,
      server_end_ip: se,
      client_ip: `${cs} ${ce}`,
      server_ip: `${ss} ${se}`,
      duration: Number(replayForm.duration),
    }
  } else {
    payload = { ...payload, ...re2pcapForm, duration: Number(re2pcapForm.duration) }
  }

  starting.value = true
  startProgress.value = { stage: 'validating', message: '正在自检网口环境并下发配置...' }

  progressTimer = window.setInterval(async () => {
    try {
      const p = await apiJson<{ success: boolean; progress: any }>('/trex/start-progress')
      if (p.success && p.progress) startProgress.value = p.progress
    } catch {
      // ignore
    }
  }, 600)

  try {

    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/trex/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    })

    if (res.success) {
      toast.success(res.message || '打流任务已启动')
      chartHistory.value = []
      await refreshStatus()
    } else {
      toast.error(res.error || '启动失败')
    }
  } catch (err: any) {
    toast.error(err.message || '启动请求失败')
  } finally {
    if (progressTimer) {
      clearInterval(progressTimer)
      progressTimer = undefined
    }
    starting.value = false
    setTimeout(() => {
      startProgress.value = null
    }, 1500)
  }
}

async function stopTask() {
  stopping.value = true
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/trex/stop', { method: 'POST' })
    if (res.success) {
      toast.success(res.message || '已停止任务')
      await refreshStatus()
    } else {
      toast.error(res.error || '停止失败')
    }
  } catch (err: any) {
    toast.error(err.message || '请求失败')
  } finally {
    stopping.value = false
  }
}

function updateChart() {
  if (!chartRef.value) return
  if (!chartInstance) {
    chartInstance = echarts.init(chartRef.value)
  }
  const times = chartHistory.value.map((d) => d.time)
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
    grid: { left: 62, right: 62, top: 76, bottom: 28 },
    xAxis: {
      type: 'category',
      data: times,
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
      { name: '发送带宽 (Mbps)', type: 'line', smooth: false, step: 'end', showSymbol: true, symbol: 'rect', symbolSize: 5, data: chartHistory.value.map((d) => d.txMbps), itemStyle: { color: '#29D9FF' }, lineStyle: { width: 2 } },
      { name: '接收带宽 (Mbps)', type: 'line', smooth: false, step: 'end', showSymbol: true, symbol: 'rect', symbolSize: 5, data: chartHistory.value.map((d) => d.rxMbps), itemStyle: { color: '#39FF88' }, lineStyle: { width: 2 } },
      { name: '发送包率 (Kpps)', type: 'line', smooth: false, showSymbol: false, yAxisIndex: 1, data: chartHistory.value.map((d) => d.txKpps), itemStyle: { color: '#FFD166' }, lineStyle: { width: 2, type: 'dashed' } },
      { name: '接收包率 (Kpps)', type: 'line', smooth: false, showSymbol: false, yAxisIndex: 1, data: chartHistory.value.map((d) => d.rxKpps), itemStyle: { color: '#FF4D6D' }, lineStyle: { width: 2, type: 'dashed' } },
    ],
  })
}

async function refreshStatus() {
  try {
    const res = await apiJson<any>('/trex/status')
    if (!res.success) return
    currentTask.value = res.task
    liveStats.value = res.live_stats
    liveStatsError.value = res.live_stats_error
    lastTask.value = res.last_task || null

    if (res.task && res.recent_logs?.length) {
      recentLogs.value = res.recent_logs
    } else if (res.last_task?.recent_logs?.length) {
      recentLogs.value = res.last_task.recent_logs
    }

    if (res.task && res.live_stats) {
      if (chartHistory.value.length === 0 && Array.isArray(res.stats_history) && res.stats_history.length > 0) {
        chartHistory.value = res.stats_history.slice(-60).map((pt: any) => ({
          time: pt.time,
          txMbps: Number(((pt.tx_bps_l1 || pt.tx_bps || 0) / 1e6).toFixed(2)),
          rxMbps: Number(((pt.rx_bps_l1 || pt.rx_bps || 0) / 1e6).toFixed(2)),
          txKpps: Number(((pt.tx_pps || 0) / 1e3).toFixed(2)),
          rxKpps: Number(((pt.rx_pps || 0) / 1e3).toFixed(2)),
        }))
      } else {
        const nowLabel = new Date().toLocaleTimeString('zh-CN', { hour12: false })
        chartHistory.value.push({
          time: nowLabel,
          txMbps: Number(((res.live_stats.tx_bps_l1 || res.live_stats.tx_bps || 0) / 1e6).toFixed(2)),
          rxMbps: Number(((res.live_stats.rx_bps_l1 || res.live_stats.rx_bps || 0) / 1e6).toFixed(2)),
          txKpps: Number(((res.live_stats.tx_pps || 0) / 1e3).toFixed(2)),
          rxKpps: Number(((res.live_stats.rx_pps || 0) / 1e3).toFixed(2)),
        })
      }
      if (chartHistory.value.length > 60) chartHistory.value.shift()
      await nextTick()
      updateChart()
    }
  } catch {
    // ignore
  } finally {
    scheduleNextPoll()
  }
}

function scheduleNextPoll() {
  if (statusTimer) clearTimeout(statusTimer)
  statusTimer = window.setTimeout(refreshStatus, currentTask.value ? 2000 : 5000)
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

function handleResize() {
  chartInstance?.resize()
}

onMounted(async () => {
  const pendingDraft = trexDraft.consumeDraft()
  await Promise.all([fetchNics(), refreshStatus()])
  if (pendingDraft) {
    await applyDraftTask(pendingDraft)
  } else {
    await loadModeResources()
  }
  window.addEventListener('resize', handleResize)
  await nextTick()
  updateChart()
})

onUnmounted(() => {
  if (statusTimer) clearTimeout(statusTimer)
  if (progressTimer) clearInterval(progressTimer)
  window.removeEventListener('resize', handleResize)
  chartInstance?.dispose()
})
</script>

<template>
  <div class="space-y-6">
    <!-- 顶部像素风极简打流引导卡 -->
    <div class="px-card">
      <div class="px-card-head">
        <span class="px-section-title">[ 端口状态 // 就绪引导 ]</span>
        <span
          class="px-tag"
          :class="isReadyToSend ? 'px-tag-green' : 'px-tag-yellow'"
        >
          <span class="px-led" :class="isReadyToSend ? 'px-led-green px-blink' : 'px-led-yellow'" />
          {{ isReadyToSend ? '已就绪' : '待绑定' }}
        </span>
      </div>

      <div class="p-4 sm:p-5">
        <div v-if="isReadyToSend && nicsData?.user_allocation" class="flex flex-wrap items-center justify-between gap-4">
          <div class="flex items-center gap-3.5">
            <div class="w-10 h-10 bg-[#163B28] border-2 border-[#39FF88] flex items-center justify-center text-[#39FF88] shrink-0">
              <CheckCircle2 class="w-5 h-5 px-icon" />
            </div>
            <div>
              <div class="text-sm font-bold text-[#E6EDF3] flex flex-wrap items-center gap-2">
                <span>网口已自动绑定就绪</span>
                <span class="px-tag px-tag-cyan">
                  {{ auth.cfgSummary?.net_mode === 'l3' ? 'L3 路由 (自动ARP)' : auth.cfgSummary?.net_mode === 'l3_static' ? 'L3 路由 (静态MAC)' : 'L2 透明模式' }}
                </span>
              </div>
              <div class="text-xs text-[#E6EDF3] font-mono mt-1">
                &gt; {{ nicsData.user_allocation.port1 }} ↔ {{ nicsData.user_allocation.port2 }}
                <template v-if="auth.cfgSummary?.net_mode === 'l3' && auth.cfgSummary?.port_info?.length === 2">
                  · P0: {{ auth.cfgSummary.port_info[0].ip }}→{{ auth.cfgSummary.port_info[0].default_gw }}
                  | P1: {{ auth.cfgSummary.port_info[1].ip }}→{{ auth.cfgSummary.port_info[1].default_gw }}
                </template>
              </div>
            </div>
          </div>
          <router-link to="/network_ports" class="px-btn px-btn-cyan px-3.5 py-2 text-xs">
            <Sliders class="w-3.5 h-3.5 px-icon" />
            [ 切换网口 / 路由配置 ]
          </router-link>
        </div>

        <div v-else class="space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 class="text-sm font-bold text-[#FFD166]">第一步：选择已插好网线的网口对（点击即可自动绑定并配置好底层环境）</h3>
              <p class="text-xs text-[#8B9BB4] mt-0.5">如需测试路由器/防火墙三层转发（L3 路由模式），请点击右侧进入路由配置。</p>
            </div>
            <router-link to="/network_ports" class="px-btn px-btn-cyan px-3 py-1.5 text-xs">
              [ 路由模式 / 仿真面板 ]
            </router-link>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-2 2xl:grid-cols-3 gap-3">
            <div
              v-for="pair in availablePairs"
              :key="`${pair.p1.name}-${pair.p2.name}`"
              class="px-inset p-3.5 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3"
              :class="pair.anyLinkUp ? 'border-[#39FF88]!' : ''"
            >
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="px-tag px-tag-cyan shrink-0">{{ pair.p1.speed_gb }}G</span>
                  <span class="font-mono text-xs font-bold text-[#E6EDF3] break-all">{{ pair.p1.name }} ↔ {{ pair.p2.name }}</span>
                </div>
                <div class="mt-1.5 flex items-center gap-2 text-[11px] font-mono">
                  <span v-if="pair.anyLinkUp" class="text-[#39FF88] inline-flex items-center gap-1">
                    <Cable class="w-3 h-3 px-icon" /> [ 链路正常 ]
                  </span>
                  <span v-else-if="pair.p1.dpdk_ready || pair.p2.dpdk_ready" class="text-[#29D9FF] inline-flex items-center gap-1">
                    <Zap class="w-3 h-3 px-icon" /> [ DPDK 就绪 ]
                  </span>
                  <span v-else class="text-[#8B9BB4]">[ 未插网线 ]</span>
                </div>
              </div>
              <button
                type="button"
                :disabled="quickBinding"
                @click="quickBindPair(pair.p1.name, pair.p2.name)"
                class="px-btn px-btn-green-solid shrink-0 px-3 py-1.5 text-xs"
              >
                {{ quickBinding ? '[ 绑定中... ]' : '[ 一键绑定 ]' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 失败排障提示 -->
    <div
      v-if="!currentTask && lastTask?.status === 'failed' && lastTask.error_message"
      class="p-4 border-2 bg-[#3D1420] border-[#FF4D6D] text-[#FFD1D9] space-y-1.5 shadow-[4px_4px_0_#05070A]"
    >
      <div class="flex items-center gap-2 text-xs font-mono font-bold text-[#FF4D6D]">
        <AlertCircle class="w-4 h-4 px-icon" />
        [ 异常告警 ] 上次打流任务异常退出 (#{{ lastTask.id }} · {{ lastTask.mode.toUpperCase() }})
      </div>
      <div class="text-xs font-mono text-[#E6EDF3]">{{ lastTask.error_message }}</div>
    </div>

    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6">
      <!-- 左侧：发流参数配置 -->
      <div class="xl:col-span-5 px-card flex flex-col">
        <div class="px-card-head">
          <span class="px-section-title">[ 打流参数配置 ]</span>
          <span v-if="currentTask" class="px-tag px-tag-green">
            <span class="px-led px-led-green px-blink" />
            运行中 PID:{{ currentTask.pid }}
          </span>
          <span v-else class="px-tag">空闲</span>
        </div>

        <div class="p-5 space-y-5 flex-1">
          <!-- 4 模式街机风格切换 -->
          <div class="grid grid-cols-4 gap-1.5 p-1.5 bg-[#0A0E14] border-2 border-[#232C3A]">
            <button
              v-for="m in [
                { id: 'stl', label: 'STL' },
                { id: 'astf', label: 'ASTF' },
                { id: 'replay', label: 'REPLAY' },
                { id: 're2pcap', label: 'RE2PCAP' },
              ]"
              :key="m.id"
              type="button"
              @click="mode = m.id as any"
              class="py-2 text-xs font-mono font-bold border-2 transition-colors cursor-pointer"
              :class="mode === m.id
                ? 'bg-[#29D9FF] border-[#9EEBFF] text-[#06131A]'
                : 'bg-[#161B22] border-transparent text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#303B4C]'"
            >
              {{ m.label }}
            </button>
          </div>

          <!-- STL 表单 -->
          <div v-if="mode === 'stl'" class="space-y-4">
            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; STL 流量模板</label>
              <select v-model="stlForm.config_file" class="px-select w-full px-3 py-2 text-xs">
                <option v-for="f in stlFiles" :key="f.value" :value="f.value">
                  [{{ f.category }}] {{ f.filename }}
                </option>
              </select>
            </div>

            <div v-if="selectedStlMeta" class="px-inset p-3 text-xs space-y-1">
              <div class="text-[#29D9FF] font-bold">{{ selectedStlMeta.summary }}</div>
              <div class="text-[#8B9BB4]">适用：{{ selectedStlMeta.use_case }}</div>
              <div class="text-[#8B9BB4]">建议：{{ selectedStlMeta.rate_advice }}</div>
              <div class="text-[#FFD166]">! {{ selectedStlMeta.risk_note }}</div>
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 速率单位</label>
                <select v-model="stlForm.stl_rate_mode" class="px-select w-full px-3 py-2 text-xs">
                  <option value="multiplier">倍率 (mult)</option>
                  <option value="percentage">端口占比 (%)</option>
                  <option value="pps">包速率 (PPS, 如 10k / 1m)</option>
                  <option value="bps_l1">L1 带宽 (如 100m / 1g)</option>
                  <option value="bps_l2">L2 带宽 (如 100m / 1g)</option>
                </select>
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 速率数值</label>
                <input v-model="stlForm.stl_rate_value" type="text" placeholder="1 或 100m_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端起始 IP（可选）</label>
                <input v-model="stlForm.client_start_ip" type="text" placeholder="留空按模板_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端结束 IP（可选）</label>
                <input v-model="stlForm.client_end_ip" type="text" placeholder="同起始即单 IP_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端起始 IP（可选）</label>
                <input v-model="stlForm.server_start_ip" type="text" placeholder="留空按模板_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端结束 IP（可选）</label>
                <input v-model="stlForm.server_end_ip" type="text" placeholder="同起始即单 IP_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>
            <div class="text-[11px] font-mono text-[#8B9BB4] -mt-1">
              &gt; 留空则使用模板默认 IP；仅填起始 IP 时按单 IP 发流，多口时自动双向对调源/目的 IP。
            </div>

            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 持续时间（秒）</label>
              <input v-model.number="stlForm.duration" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
            </div>
          </div>

          <!-- ASTF 表单 -->
          <div v-else-if="mode === 'astf'" class="space-y-3.5">
            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; ASTF 流量模板</label>
              <select v-model="astfForm.config_file" class="px-select w-full px-3 py-2 text-xs">
                <option v-for="f in astfFiles" :key="f.value" :value="f.value">{{ f.label }}</option>
              </select>
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 新建连接速率 CPS（可选）</label>
                <input v-model="astfForm.astf_cps" type="text" placeholder="留空按模板_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; IP 偏移步长</label>
                <input v-model="astfForm.ip_offset" type="text" placeholder="1.0.0.0_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端起始 IP</label>
                <input v-model="astfForm.client_start_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端结束 IP</label>
                <input v-model="astfForm.client_end_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端起始 IP</label>
                <input v-model="astfForm.server_start_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端结束 IP</label>
                <input v-model="astfForm.server_end_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>
            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 持续时间（秒）</label>
              <input v-model.number="astfForm.duration" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
            </div>
          </div>

          <!-- Replay 表单 -->
          <div v-else-if="mode === 'replay'" class="space-y-3.5">
            <div class="px-inset p-3 text-xs font-mono flex justify-between">
              <span>内置 AV 样本: <strong class="text-[#29D9FF]">{{ pcapCounts.AV }}</strong></span>
              <span>IPS 样本: <strong class="text-[#39FF88]">{{ pcapCounts.IPS }}</strong></span>
            </div>
            <div class="grid grid-cols-3 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; AV 样本数</label>
                <input v-model.number="replayForm.av_num" type="number" min="0" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; IPS 样本数</label>
                <input v-model.number="replayForm.ips_num" type="number" min="0" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 速率 (CPS)</label>
                <input v-model.number="replayForm.cps" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端起始 IP</label>
                <input v-model="replayForm.client_start_ip" type="text" placeholder="2.13.1.1_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端结束 IP</label>
                <input v-model="replayForm.client_end_ip" type="text" placeholder="2.13.1.10_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端起始 IP</label>
                <input v-model="replayForm.server_start_ip" type="text" placeholder="1.13.1.1_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端结束 IP</label>
                <input v-model="replayForm.server_end_ip" type="text" placeholder="1.13.1.10_" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>
            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 持续时间（秒）</label>
              <input v-model.number="replayForm.duration" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
            </div>
          </div>

          <!-- RE2PCAP 表单 -->
          <div v-else class="space-y-3.5">
            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 压缩包下载地址 (zip / tar.gz)</label>
              <input v-model="re2pcapForm.download_url" type="url" placeholder="http://_" class="px-input w-full px-3 py-2 text-xs" />
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 速率 (CPS)</label>
                <input v-model.number="re2pcapForm.cps" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 持续时间（秒）</label>
                <input v-model.number="re2pcapForm.duration" type="number" min="1" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 客户端 IP 范围</label>
                <input v-model="re2pcapForm.client_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
              <div>
                <label class="block text-xs font-mono text-[#8B9BB4] mb-1">&gt; 服务端 IP 范围</label>
                <input v-model="re2pcapForm.server_ip" type="text" class="px-input w-full px-3 py-2 text-xs" />
              </div>
            </div>
          </div>

          <!-- 像素分段启动进度条 -->
          <div v-if="startProgress" class="px-inset p-3 border-[#29D9FF]! text-xs text-[#29D9FF] space-y-2">
            <div class="font-mono">&gt; {{ startProgress.message }}</div>
            <PixelBar
              v-if="startProgress.percent != null"
              :percent="startProgress.percent"
              :segments="16"
              tone="cyan"
            />
          </div>

          <!-- 启动 / 停止操作按钮 -->
          <div class="pt-1">
            <button
              v-if="!currentTask"
              type="button"
              :disabled="starting || !isReadyToSend"
              @click="startTask"
              class="px-btn px-btn-green-solid w-full py-3 text-sm"
            >
              <Play class="w-4 h-4 px-icon" />
              {{ starting ? '[ 正在启动引擎... ]' : '[ 开始打流 ]' }}
            </button>
            <button
              v-else
              type="button"
              :disabled="stopping"
              @click="stopTask"
              class="px-btn px-btn-red w-full py-3 text-sm"
            >
              <Square class="w-4 h-4 px-icon" />
              {{ stopping ? '[ 正在停止... ]' : '[ 停止当前打流任务 ]' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 右侧：实时遥测与单口对比 -->
      <div class="xl:col-span-7 space-y-5">
        <div class="px-card">
          <div class="px-card-head">
            <span class="px-section-title flex items-center gap-2">
              <Activity class="w-4 h-4 px-icon" />
              [ 实时流量监控 ]
            </span>
            <span class="text-[11px] font-mono text-[#8B9BB4] truncate">
              {{ currentTask ? `${currentTask.mode.toUpperCase()} · ${currentTask.config_file}` : liveStatsError || '待机中' }}
            </span>
          </div>

          <div class="p-5 space-y-4">
            <!-- 6 个游戏化像素仪表卡 -->
            <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7]">[ 总发送带宽 (L1) ]</div>
                <div class="mt-1 text-base sm:text-lg px-num-font font-bold text-[#29D9FF]">
                  {{ formatBps(liveStats?.tx_bps_l1 || liveStats?.tx_bps || 0) }}
                </div>
              </div>
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7]">[ 总接收带宽 (L1) ]</div>
                <div class="mt-1 text-base sm:text-lg px-num-font font-bold text-[#39FF88]">
                  {{ formatBps(liveStats?.rx_bps_l1 || liveStats?.rx_bps || 0) }}
                </div>
              </div>
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7]">[ 收发包速率 (PPS) ]</div>
                <div class="mt-1 text-xs sm:text-sm px-num-font font-bold text-[#FFD166]">
                  {{ formatRateCount(liveStats?.tx_pps || 0, 'pps') }} / {{ formatRateCount(liveStats?.rx_pps || 0, 'pps') }}
                </div>
              </div>
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7]">[ 新建速率 / 活跃流 ]</div>
                <div class="mt-1 text-xs sm:text-sm px-num-font font-bold text-[#E6EDF3]">
                  {{ formatRateCount(liveStats?.tx_cps || 0, 'cps') }} · {{ liveStats?.active_flows || 0 }}
                </div>
              </div>
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7]">[ 丢包速率 ]</div>
                <div class="mt-1 text-xs sm:text-sm px-num-font font-bold" :class="(liveStats?.drop_rate_bps || 0) > 0 ? 'text-[#FF4D6D]' : 'text-[#E6EDF3]'">
                  {{ formatBps(liveStats?.drop_rate_bps || 0) }}
                </div>
              </div>
              <div class="px-inset p-3">
                <div class="text-[11px] font-mono text-[#9FB0C7] whitespace-nowrap">[ CPU / 队列满 ]</div>
                <div class="mt-1.5">
                  <PixelBar
                    :percent="liveStats?.cpu_util || 0"
                    :segments="6"
                    :tone="(liveStats?.cpu_util || 0) > 80 ? 'red' : (liveStats?.cpu_util || 0) > 50 ? 'yellow' : 'green'"
                    :label="`${(liveStats?.cpu_util || 0).toFixed(1)}% · Q:${liveStats?.queue_full || 0}`"
                  />
                </div>
              </div>
            </div>

            <!-- ECharts 像素折线图 -->
            <div class="px-inset p-2">
              <div ref="chartRef" class="w-full h-64" />
            </div>

            <!-- Retro Terminal 单口收发对比表 -->
            <div v-if="liveStats?.ports?.length" class="overflow-x-auto border-2 border-[#232C3A]">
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
                  <tr v-for="p in liveStats.ports" :key="p.port_id">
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

        <!-- 实时日志终端匣 -->
        <div class="px-card">
          <button
            type="button"
            @click="showLogs = !showLogs"
            class="w-full px-card-head cursor-pointer hover:bg-[#1C2330] transition-colors"
          >
            <span class="px-section-title flex items-center gap-2">
              <TerminalSquare class="w-4 h-4 px-icon" />
              [ 运行日志 // 最近 {{ recentLogs.length }} 行 ]
            </span>
            <ChevronUp v-if="showLogs" class="w-4 h-4 text-[#29D9FF] px-icon" />
            <ChevronDown v-else class="w-4 h-4 text-[#29D9FF] px-icon" />
          </button>
          <pre
            v-if="showLogs"
            class="m-4 px-inset p-3 text-[11px] font-mono text-[#39FF88]/90 overflow-auto max-h-56 whitespace-pre-wrap"
          >{{ recentLogs.length ? recentLogs.join('\n') : '> 暂无运行输出日志_' }}</pre>
        </div>
      </div>
    </div>
  </div>
</template>
