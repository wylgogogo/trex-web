<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { ArrowDown, ArrowUp, Copy, Plus, Save, Trash2 } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useToast } from '../composables/useToast'
import type { AstfProfileEntry } from '../types'

const { toast } = useToast()

interface FlowItem {
  id: string
  protocol: string
  name: string
  server_port: number
  weight: number
  cps: number
  repeat: number
  delay_us: number
  request_payload: string
  response_payload: string
}

const PROTOCOL_TEMPLATES: Record<string, { label: string; server_port: number; weight: number; cps: number; delay_us: number; request_payload: string; response_payload: string; transport: 'tcp' | 'udp' }> = {
  http: {
    label: 'HTTP',
    server_port: 80,
    weight: 40,
    cps: 10,
    delay_us: 0,
    request_payload: 'GET /index.html HTTP/1.1\r\nHost: demo.local\r\nUser-Agent: TREX-WEB\r\n\r\n',
    response_payload: 'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5\r\n\r\nhello',
    transport: 'tcp',
  },
  dns: {
    label: 'DNS (UDP)',
    server_port: 53,
    weight: 10,
    cps: 5,
    delay_us: 0,
    request_payload: '',
    response_payload: '',
    transport: 'udp',
  },
  mysql: {
    label: 'MySQL',
    server_port: 3306,
    weight: 15,
    cps: 6,
    delay_us: 100000,
    request_payload: 'SELECT 1;\n',
    response_payload: '\x01',
    transport: 'tcp',
  },
  redis: {
    label: 'Redis',
    server_port: 6379,
    weight: 12,
    cps: 8,
    delay_us: 50000,
    request_payload: '*2\r\n$3\r\nGET\r\n$6\r\nuser:1\r\n',
    response_payload: '$5\r\nvalue\r\n',
    transport: 'tcp',
  },
  postgres: {
    label: 'PostgreSQL',
    server_port: 5432,
    weight: 12,
    cps: 5,
    delay_us: 90000,
    request_payload: 'Q\x00\x00\x00\x0eSELECT 1;\x00',
    response_payload: 'C\x00\x00\x00\rSELECT 1\x00Z\x00\x00\x00\x05I',
    transport: 'tcp',
  },
  smtp: {
    label: 'SMTP',
    server_port: 25,
    weight: 10,
    cps: 4,
    delay_us: 120000,
    request_payload: 'EHLO demo.local\r\n',
    response_payload: '250 OK\r\n',
    transport: 'tcp',
  },
  ftp: {
    label: 'FTP',
    server_port: 21,
    weight: 10,
    cps: 4,
    delay_us: 120000,
    request_payload: 'RETR demo.txt\r\n',
    response_payload: '150 Opening BINARY mode data connection\r\n226 Transfer complete\r\n',
    transport: 'tcp',
  },
  sip: {
    label: 'SIP',
    server_port: 5060,
    weight: 10,
    cps: 4,
    delay_us: 130000,
    request_payload: 'INVITE sip:user@demo.local SIP/2.0\r\nVia: SIP/2.0/UDP demo.local\r\n\r\n',
    response_payload: 'SIP/2.0 200 OK\r\nVia: SIP/2.0/UDP demo.local\r\n\r\n',
    transport: 'tcp',
  },
  pop3: {
    label: 'POP3',
    server_port: 110,
    weight: 8,
    cps: 3,
    delay_us: 140000,
    request_payload: 'RETR 1\r\n',
    response_payload: '+OK 120 octets\r\nhello from trex\r\n.\r\n',
    transport: 'tcp',
  },
  imap: {
    label: 'IMAP',
    server_port: 143,
    weight: 8,
    cps: 3,
    delay_us: 140000,
    request_payload: 'a004 FETCH 1 BODY[]\r\n',
    response_payload: 'a004 OK FETCH completed\r\n',
    transport: 'tcp',
  },
  rtsp: {
    label: 'RTSP',
    server_port: 554,
    weight: 8,
    cps: 3,
    delay_us: 160000,
    request_payload: 'DESCRIBE rtsp://demo.local/stream RTSP/1.0\r\n\r\n',
    response_payload: 'RTSP/1.0 200 OK\r\n\r\n',
    transport: 'tcp',
  },
}

const customFiles = ref<AstfProfileEntry[]>([])
const selectedFilename = ref('')
const saveFilename = ref('custom_mix.py')
const profileName = ref('SmartMixProfile')
const defaultHost = ref('demo.local')
const ipOffset = ref('1.0.0.0')
const clientRange = reactive({ start: '16.0.0.1', end: '16.0.0.100' })
const serverRange = reactive({ start: '48.0.0.1', end: '48.0.0.100' })

const flows = ref<FlowItem[]>([])
const editingIdx = ref<number>(0)
const pieRef = ref<HTMLDivElement | null>(null)
let pieChart: echarts.ECharts | null = null

const totalCps = computed(() => Number(flows.value.reduce((acc, f) => acc + Number(f.cps || 0), 0).toFixed(4)))

function makeFlow(protoKey: string): FlowItem {
  const tpl = PROTOCOL_TEMPLATES[protoKey] || PROTOCOL_TEMPLATES.http
  const idx = flows.value.length + 1
  return {
    id: `${protoKey}_${Date.now()}_${idx}`,
    protocol: protoKey,
    name: `${tpl.label.split(' ')[0]}_${idx}`,
    server_port: tpl.server_port,
    weight: tpl.weight,
    cps: tpl.cps,
    repeat: 1,
    delay_us: tpl.delay_us,
    request_payload: tpl.request_payload,
    response_payload: tpl.response_payload,
  }
}

function addFlow(protoKey: string) {
  flows.value.push(makeFlow(protoKey))
  editingIdx.value = flows.value.length - 1
}

function removeFlow(idx: number) {
  flows.value.splice(idx, 1)
  if (editingIdx.value >= flows.value.length) {
    editingIdx.value = Math.max(0, flows.value.length - 1)
  }
}

function cloneFlow(idx: number) {
  const src = flows.value[idx]
  if (!src) return
  flows.value.splice(idx + 1, 0, {
    ...src,
    id: `${src.protocol}_${Date.now()}`,
    name: `${src.name}_copy`,
  })
  editingIdx.value = idx + 1
}

function moveFlow(idx: number, delta: number) {
  const target = idx + delta
  if (target < 0 || target >= flows.value.length) return
  const arr = [...flows.value]
  const [item] = arr.splice(idx, 1)
  arr.splice(target, 0, item)
  flows.value = arr
  editingIdx.value = target
}

const generatedCode = computed(() => {
  const clsName = (profileName.value || 'SmartMixProfile').replace(/[^A-Za-z0-9_]/g, '') || 'SmartMixProfile'
  const meta = {
    version: 1,
    profile_name: clsName,
    default_host: defaultHost.value,
    ip_offset: ipOffset.value,
    client_range: [clientRange.start, clientRange.end],
    server_range: [serverRange.start, serverRange.end],
    astf_cps: totalCps.value,
    flows: flows.value.map(({ id: _id, ...rest }) => ({
      ...rest,
      server_port: Math.max(1, Math.min(65535, Math.round(Number(rest.server_port) || (rest.protocol === 'dns' ? 53 : 80)))),
      repeat: Math.max(1, Math.round(Number(rest.repeat) || 1)),
      delay_us: Math.max(0, Math.round(Number(rest.delay_us) || 0)),
      cps: Math.max(0.1, Number(rest.cps) || 1),
    })),
  }

  const methods = flows.value.map((f, idx) => {
    const req = JSON.stringify(f.request_payload || '')
    const resp = JSON.stringify(f.response_payload || '')
    const rep = Math.max(1, Math.round(Number(f.repeat) || 1))
    const dly = Math.max(0, Math.round(Number(f.delay_us) || 0))
    const isUdp = f.protocol === 'dns'
    const portNum = Math.max(1, Math.min(65535, Math.round(Number(f.server_port) || (isUdp ? 53 : 80))))
    const cpsVal = Math.max(0.1, Number(f.cps) || 1)

    if (isUdp) {
      return `    def create_flow_${idx}(self, ip_gen):
        prog_c = ASTFProgram(stream=False)
        prog_s = ASTFProgram(stream=False)
        dns_query = bytes.fromhex("001c1234010000010000000000000464656d6f056c6f63616c0000010001")
        dns_response = bytes.fromhex("002c1234818000010001000000000464656d6f056c6f63616c0000010001c00c000100010000003c000401010101")
        for _ in range(${rep}):
            prog_c.send_msg(dns_query)
            prog_s.recv_msg(1)
            ${dly > 0 ? `prog_s.delay(${dly})` : '# no delay'}
            prog_s.send_msg(dns_response)
            prog_c.recv_msg(1)
        assoc = ASTFAssociationRule(port=${portNum})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${portNum}, cps=${cpsVal}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(f.name || `Flow_${idx + 1}`)}
        )`
    }

    return `    def create_flow_${idx}(self, ip_gen):
        prog_c = ASTFProgram()
        prog_s = ASTFProgram()
        req = (${req}).encode("latin-1")
        resp = (${resp}).encode("latin-1")
        for _ in range(${rep}):
            if req:
                prog_c.send(req)
                prog_s.recv(len(req))
            ${dly > 0 ? `prog_s.delay(${dly})` : '# no delay'}
            if resp:
                prog_s.send(resp)
                prog_c.recv(len(resp))
        assoc = ASTFAssociationRule(port=${portNum})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${portNum}, cps=${cpsVal}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(f.name || `Flow_${idx + 1}`)}
        )`
  })

  const calls = flows.value.map((_, i) => `            self.create_flow_${i}(ip_gen),`).join('\n')

  return `from trex.astf.api import *
# TREX_WEB_ASTF_META: ${JSON.stringify(meta)}
# 默认 Host: ${defaultHost.value}


class ${clsName}(object):
${methods.join('\n\n')}

    def get_profile(self, tunables=None, **kwargs):
        ip_gen = ASTFIPGen(
            dist_client=ASTFIPGenDist(ip_range=[${JSON.stringify(clientRange.start)}, ${JSON.stringify(clientRange.end)}], distribution="seq"),
            dist_server=ASTFIPGenDist(ip_range=[${JSON.stringify(serverRange.start)}, ${JSON.stringify(serverRange.end)}], distribution="seq"),
            glob=ASTFIPGenGlobal(ip_offset=${JSON.stringify(ipOffset.value)}),
        )
        templates = [
${calls}
        ]
        return ASTFProfile(default_ip_gen=ip_gen, templates=templates)


def register():
    return ${clsName}()
`
})

function updatePieChart() {
  if (!pieRef.value) return
  if (!pieChart) pieChart = echarts.init(pieRef.value)
  pieChart.setOption({
    backgroundColor: '#0A0E14',
    color: ['#39FF88', '#29D9FF', '#FFD166', '#FF4D6D', '#6EE7B7', '#7DD3FC'],
    tooltip: {
      trigger: 'item',
      backgroundColor: '#11161F',
      borderColor: '#29D9FF',
      borderWidth: 2,
      textStyle: { color: '#E6EDF3', fontFamily: 'JetBrains Mono, monospace', fontSize: 11 },
      extraCssText: 'border-radius: 0; box-shadow: 4px 4px 0 #05070A;',
    },
    series: [
      {
        type: 'pie',
        radius: ['42%', '70%'],
        itemStyle: { borderColor: '#0A0E14', borderWidth: 2 },
        label: { color: '#E6EDF3', fontFamily: 'JetBrains Mono, monospace', fontSize: 10 },
        data: flows.value.map((f) => ({ name: f.name, value: Number(f.cps || f.weight || 1) })),
      },
    ],
  })
}

watch(flows, async () => {
  await nextTick()
  updatePieChart()
}, { deep: true })

async function loadCustomList() {
  const res = await apiJson<{ success: boolean; files: AstfProfileEntry[] }>('/trex/config-files/astf?scope=customize')
  if (res.success) {
    customFiles.value = res.files
  }
}

async function loadProfile(filename: string) {
  if (!filename) return
  try {
    const res = await apiJson<any>(`/trex/astf/profile?filename=${encodeURIComponent(filename)}`)
    if (res.success && res.metadata) {
      const m = res.metadata
      saveFilename.value = res.filename
      if (m.profile_name) profileName.value = m.profile_name
      if (m.default_host) defaultHost.value = m.default_host
      if (m.ip_offset) ipOffset.value = m.ip_offset
      if (m.client_range?.[0]) clientRange.start = m.client_range[0]
      if (m.client_range?.[1]) clientRange.end = m.client_range[1]
      if (m.server_range?.[0]) serverRange.start = m.server_range[0]
      if (m.server_range?.[1]) serverRange.end = m.server_range[1]
      if (Array.isArray(m.flows) && m.flows.length) {
        flows.value = m.flows.map((f: any, idx: number) => ({
          id: `${f.protocol || 'flow'}_${idx}_${Date.now()}`,
          protocol: f.protocol || 'http',
          name: f.name || `Flow_${idx + 1}`,
          server_port: Number(f.server_port || 80),
          weight: Number(f.weight || 10),
          cps: Number(f.cps || 5),
          repeat: Number(f.repeat || 1),
          delay_us: Number(f.delay_us || 0),
          request_payload: f.request_payload || '',
          response_payload: f.response_payload || '',
        }))
        editingIdx.value = 0
      }
      toast.success(`已加载自定义配置: ${res.filename}`)
    }
  } catch (err: any) {
    toast.error(err.message || '加载失败')
  }
}

async function saveProfile() {
  if (!flows.value.length) {
    toast.error('请至少添加一个业务流模板')
    return
  }
  try {
    const res = await apiJson<any>('/trex/astf/profile', {
      method: 'POST',
      body: JSON.stringify({ filename: saveFilename.value.trim(), content: generatedCode.value }),
    })
    if (res.success) {
      toast.success(res.message || '保存成功')
      await loadCustomList()
      selectedFilename.value = res.ref_name
    } else {
      toast.error(res.error || '保存失败')
    }
  } catch (err: any) {
    toast.error(err.message || '保存失败')
  }
}

async function deleteProfile() {
  if (!selectedFilename.value) return
  try {
    const res = await apiJson<any>(`/trex/astf/profile?filename=${encodeURIComponent(selectedFilename.value)}`, {
      method: 'DELETE',
    })
    if (res.success) {
      toast.success(res.message || '已删除')
      selectedFilename.value = ''
      await loadCustomList()
    } else {
      toast.error(res.error || '删除失败')
    }
  } catch (err: any) {
    toast.error(err.message || '删除失败')
  }
}

onMounted(async () => {
  flows.value = [makeFlow('http'), makeFlow('dns')]
  await loadCustomList()
  await nextTick()
  updatePieChart()
})

onUnmounted(() => {
  pieChart?.dispose()
})
</script>

<template>
  <div class="space-y-6">
    <!-- 顶部保存/加载工具条 -->
    <div class="px-card p-4 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2">
        <select v-model="selectedFilename" @change="loadProfile(selectedFilename)" class="px-select px-3 py-2 text-xs">
          <option value="">-- 加载已有自定义配置 --</option>
          <option v-for="f in customFiles" :key="f.value" :value="f.value">{{ f.filename }}</option>
        </select>
        <button
          v-if="selectedFilename"
          @click="deleteProfile"
          class="px-btn px-btn-red px-3 py-2 text-xs"
        >
          [ 删除模板 ]
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <input v-model="saveFilename" type="text" placeholder="文件名.py_" class="px-input px-3 py-2 text-xs" />
        <button @click="saveProfile" class="px-btn px-btn-green-solid px-4 py-2 text-xs">
          <Save class="w-3.5 h-3.5 px-icon" />
          [ 保存模板 ]
        </button>
      </div>
    </div>

    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6">
      <!-- 协议库与全局配置 -->
      <div class="xl:col-span-4 space-y-5">
        <div class="px-card">
          <div class="px-card-head">
            <span class="px-section-title">[ 协议模板库 ]</span>
            <span class="px-tag px-tag-cyan">点击添加</span>
          </div>
          <div class="p-4 grid grid-cols-2 sm:grid-cols-3 gap-2">
            <button
              v-for="(tpl, key) in PROTOCOL_TEMPLATES"
              :key="key"
              type="button"
              @click="addFlow(String(key))"
              class="px-btn py-2 px-1.5 text-[11px] whitespace-nowrap"
            >
              <Plus class="w-3 h-3 text-[#39FF88] px-icon shrink-0" />
              {{ tpl.label.split(' ')[0] }}
            </button>
          </div>
        </div>

        <div class="px-card">
          <div class="px-card-head">
            <span class="px-section-title">[ 全局 IP 池配置 ]</span>
            <span class="px-tag px-tag-green">总 CPS {{ totalCps }}</span>
          </div>
          <div class="p-4 space-y-3 text-xs">
            <div class="grid grid-cols-2 gap-2.5">
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">模板类名 (Profile)</label>
                <input v-model="profileName" class="px-input w-full px-2.5 py-1.5" />
              </div>
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">IP 偏移步长</label>
                <input v-model="ipOffset" class="px-input w-full px-2.5 py-1.5" />
              </div>
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">客户端起始 IP</label>
                <input v-model="clientRange.start" class="px-input w-full px-2.5 py-1.5" />
              </div>
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">客户端结束 IP</label>
                <input v-model="clientRange.end" class="px-input w-full px-2.5 py-1.5" />
              </div>
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">服务端起始 IP</label>
                <input v-model="serverRange.start" class="px-input w-full px-2.5 py-1.5" />
              </div>
              <div>
                <label class="block text-[#8B9BB4] font-mono mb-1">服务端结束 IP</label>
                <input v-model="serverRange.end" class="px-input w-full px-2.5 py-1.5" />
              </div>
            </div>
            <div class="px-inset p-2">
              <div ref="pieRef" class="w-full h-44" />
            </div>
          </div>
        </div>
      </div>

      <!-- 中间：流列表与编辑 -->
      <div class="xl:col-span-4 space-y-4">
        <div class="px-card">
          <div class="px-card-head">
            <span class="px-section-title">[ 业务流列表 ({{ flows.length }}) ]</span>
          </div>
          <div class="p-4 space-y-2 max-h-72 overflow-y-auto">
            <div
              v-for="(f, idx) in flows"
              :key="f.id"
              @click="editingIdx = idx"
              class="p-2.5 border-2 cursor-pointer flex items-center justify-between gap-2"
              :class="editingIdx === idx ? 'bg-[#103244] border-[#29D9FF]' : 'bg-[#0A0E14] border-[#232C3A] hover:border-[#4A5B73]'"
            >
              <div class="min-w-0">
                <div class="text-xs font-bold text-[#E6EDF3] truncate">
                  <span v-if="editingIdx === idx" class="text-[#39FF88]">▶ </span>{{ f.name }}
                </div>
                <div class="text-[11px] text-[#8B9BB4] font-mono">{{ f.protocol.toUpperCase() }} :{{ f.server_port }} · CPS {{ f.cps }}</div>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <button type="button" @click.stop="moveFlow(idx, -1)" class="p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"><ArrowUp class="w-3.5 h-3.5 px-icon" /></button>
                <button type="button" @click.stop="moveFlow(idx, 1)" class="p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"><ArrowDown class="w-3.5 h-3.5 px-icon" /></button>
                <button type="button" @click.stop="cloneFlow(idx)" class="p-1 text-[#8B9BB4] hover:text-[#29D9FF] cursor-pointer"><Copy class="w-3.5 h-3.5 px-icon" /></button>
                <button type="button" @click.stop="removeFlow(idx)" class="p-1 text-[#8B9BB4] hover:text-[#FF4D6D] cursor-pointer"><Trash2 class="w-3.5 h-3.5 px-icon" /></button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="flows[editingIdx]" class="px-card">
          <div class="px-card-head">
            <span class="px-section-title">[ 编辑业务流 // {{ flows[editingIdx].name }} ]</span>
          </div>
          <div class="p-4 grid grid-cols-2 gap-2.5 text-xs">
            <div>
              <label class="block text-[#8B9BB4] font-mono mb-1">流名称</label>
              <input v-model="flows[editingIdx].name" class="px-input w-full px-2.5 py-1.5" />
            </div>
            <div>
              <label class="block text-[#8B9BB4] font-mono mb-1">目的端口</label>
              <input v-model.number="flows[editingIdx].server_port" type="number" class="px-input w-full px-2.5 py-1.5" />
            </div>
            <div>
              <label class="block text-[#8B9BB4] font-mono mb-1">新建速率 (CPS)</label>
              <input v-model.number="flows[editingIdx].cps" type="number" step="0.1" class="px-input w-full px-2.5 py-1.5" />
            </div>
            <div>
              <label class="block text-[#8B9BB4] font-mono mb-1">交互轮次</label>
              <input v-model.number="flows[editingIdx].repeat" type="number" min="1" step="1" class="px-input w-full px-2.5 py-1.5" />
            </div>
            <div class="col-span-2">
              <label class="block text-[#8B9BB4] font-mono mb-1">响应延迟 (us，整数，0=无延迟)</label>
              <input v-model.number="flows[editingIdx].delay_us" type="number" min="0" step="1" class="px-input w-full px-2.5 py-1.5" />
            </div>
            <div class="col-span-2">
              <label class="block text-[#8B9BB4] font-mono mb-1">请求载荷</label>
              <textarea v-model="flows[editingIdx].request_payload" rows="3" class="px-textarea w-full px-2.5 py-1.5 text-xs" />
            </div>
            <div class="col-span-2">
              <label class="block text-[#8B9BB4] font-mono mb-1">响应载荷</label>
              <textarea v-model="flows[editingIdx].response_payload" rows="3" class="px-textarea w-full px-2.5 py-1.5 text-xs" />
            </div>
          </div>
        </div>
      </div>

      <!-- 右侧：实时 Python 代码预览 -->
      <div class="xl:col-span-4 px-card flex flex-col min-w-0">
        <div class="px-card-head gap-2">
          <span class="px-section-title text-xs whitespace-nowrap">[ Python 模板源码预览 ]</span>
          <span class="px-tag px-tag-green shrink-0">ASTF 源码</span>
        </div>
        <div class="p-4 flex-1 flex flex-col">
          <pre class="flex-1 px-inset p-3 text-[11px] font-mono text-[#39FF88]/90 overflow-auto max-h-[640px]">{{ generatedCode }}</pre>
        </div>
      </div>
    </div>
  </div>
</template>
