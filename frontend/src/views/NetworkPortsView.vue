<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Cpu,
  FileCode2,
  LayoutGrid,
  Lightbulb,
  Link2,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  ScanSearch,
  ShieldCheck,
  Sliders,
  Sparkles,
  Trash2,
  Wrench,
  X,
} from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import PixelLoader from '../components/PixelLoader.vue'
import type {
  AdminNicItem,
  CfgSummary,
  DiscoveredNic,
  DpdkEnvironment,
  DutRouteHint,
  NicPort,
  NicRow,
  NicSlot,
  NicsResponse,
  PortAllocationItem,
  RoutePreset,
} from '../types'

interface EditablePort {
  name: string
  pair: string
  label: string
  pci: string
  media_type: 'optical' | 'electrical'
  speed_gb: number
  position: number
}

interface EditableSlot {
  id: string
  title: string
  type: 'optical' | 'electrical' | 'mixed' | 'empty'
  cols: number
  row_count: number
  special: boolean
  ports: EditablePort[]
}

interface EditableRow {
  id: string
  title: string
  slots: EditableSlot[]
}

const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

// 运行数据
const loading = ref(true)
const submitting = ref(false)
const envFixing = ref(false)
const chassisName = ref('TRex 测试设备前面板')
const rows = ref<NicRow[]>([])
const environment = ref<DpdkEnvironment | null>(null)
const allocationList = ref<PortAllocationItem[]>([])
const userAllocation = ref<PortAllocationItem | null>(null)
const cfgSummary = ref<CfgSummary | null>(null)
const routePresets = ref<RoutePreset[]>([])

// 选口与配置
const selectedPair = ref<[string, string] | null>(null)
const hoveredPort = ref<NicPort | null>(null)
const activeTab = ref<'panel' | 'config' | 'current'>('panel')
const netMode = ref<'l2' | 'l3' | 'l3_static'>('l2')
const form = reactive({
  port0_ip: '192.168.10.2',
  port0_gw: '192.168.10.1',
  port0_vlan: '',
  port0_gw_mac: '',
  port1_ip: '192.168.20.2',
  port1_gw: '192.168.20.1',
  port1_vlan: '',
  port1_gw_mac: '',
  cores: 1,
  stack: '',
})

const previewYaml = ref('')
const dutRoutes = ref<DutRouteHint[]>([])
const previewError = ref('')

// 管理员机箱布局编辑 & 一键识别状态
const editorMode = ref(false)
const adminTab = ref<'nics' | 'layout'>('nics')
const discovering = ref(false)
const savingLayout = ref(false)
const savingAdminNicCfg = ref(false)
const blinkingPort = ref<string | null>(null)
const discoveredNics = ref<DiscoveredNic[]>([])
const allNics = ref<AdminNicItem[]>([])
const managementMode = ref<'auto' | 'manual'>('auto')
const adminRows = ref<Array<{
  pci: string
  name: string
  detected_ifname: string
  is_management: boolean
  pair_pci: string
  raw: AdminNicItem
}>>([])
const managementNics = ref<Array<{ name: string; pci: string; model: string; ipv4_addrs: string[] }>>([])
const editChassisName = ref('TRex 测试设备前面板')
const editRows = ref<EditableRow[]>([])
const activeEditTarget = ref<{ rowIdx: number; slotIdx: number; position: number } | null>(null)
const dragPayload = ref<{
  kind: 'pool' | 'slot'
  nic?: DiscoveredNic
  fromRowIdx?: number
  fromSlotIdx?: number
  fromPosition?: number
} | null>(null)

let pollTimer: number | undefined
let initializedSelection = false

const portMap = computed(() => {
  const map: Record<string, NicPort> = {}
  for (const r of rows.value) {
    for (const s of r.slots) {
      for (const p of s.ports) {
        map[p.name] = p
      }
    }
  }
  return map
})

const selectedPortObjs = computed(() => {
  if (!selectedPair.value) return null
  const p1 = portMap.value[selectedPair.value[0]]
  const p2 = portMap.value[selectedPair.value[1]]
  return p1 && p2 ? [p1, p2] : null
})

const currentDisplayPorts = computed<[NicPort, NicPort] | null>(() => {
  if (selectedPortObjs.value) return [selectedPortObjs.value[0], selectedPortObjs.value[1]]
  if (userAllocation.value) {
    const p1 = portMap.value[userAllocation.value.port1]
    const p2 = portMap.value[userAllocation.value.port2]
    if (p1 && p2) return [p1, p2]
  }
  return null
})

const currentModeLabel = computed(() => {
  const m = selectedPair.value ? netMode.value : (cfgSummary.value?.net_mode || netMode.value)
  if (m === 'l3') return '路由模式 (L3 自动ARP)'
  if (m === 'l3_static') return '路由模式 (L3 静态MAC)'
  if (m === 'l2') return '透明/桥接模式 (L2)'
  return '未配置'
})

function getSlotPortsGrid(slot: NicSlot): Array<{ position: number; port: NicPort | null }> {
  const cols = slot.cols || 4
  const rowCount = slot.row_count || (slot.layout === 'dual-row' ? 2 : 1)
  const total = cols * rowCount
  const byPos = new Map<number, NicPort>()
  slot.ports.forEach((p, idx) => {
    const pos = p.position !== undefined ? p.position : idx
    byPos.set(pos, p)
  })
  const cells: Array<{ position: number; port: NicPort | null }> = []
  for (let i = 0; i < total; i++) {
    cells.push({ position: i, port: byPos.get(i) || null })
  }
  return cells
}

function portImageUrl(mediaType: string | undefined) {
  return mediaType === 'optical' ? '/li.jpg' : '/el.jpg'
}

function getPortVisualState(port: NicPort) {
  if (selectedPair.value?.[0] === port.name) return 'primary-selected'
  if (selectedPair.value?.[1] === port.name) return 'pair-selected'
  if (port.allocated_by && port.allocated_by !== auth.username) return 'occupied'
  return 'available'
}

function buildOptionsPayload() {
  return {
    port0_ip: form.port0_ip.trim(),
    port0_gw: form.port0_gw.trim(),
    port0_vlan: form.port0_vlan ? Number(form.port0_vlan) : null,
    port0_gw_mac: form.port0_gw_mac.trim(),
    port1_ip: form.port1_ip.trim(),
    port1_gw: form.port1_gw.trim(),
    port1_vlan: form.port1_vlan ? Number(form.port1_vlan) : null,
    port1_gw_mac: form.port1_gw_mac.trim(),
    cores: Number(form.cores) || 1,
    stack: form.stack,
  }
}

async function loadNics() {
  try {
    const res = await apiJson<NicsResponse>('/api/nics')
    if (res.success) {
      chassisName.value = res.chassis_name || 'TRex 测试设备前面板'
      rows.value = res.rows
      environment.value = res.environment
      allocationList.value = res.allocation_list || []
      userAllocation.value = res.user_allocation
      cfgSummary.value = res.cfg_summary
      routePresets.value = res.route_presets || []

      if (!initializedSelection) {
        initializedSelection = true
        if (res.user_allocation) {
          selectedPair.value = [res.user_allocation.port1, res.user_allocation.port2]
        }
        if (res.cfg_summary && res.cfg_summary.exists) {
          const m = res.cfg_summary.net_mode
          if (m === 'l2' || m === 'l3' || m === 'l3_static') {
            netMode.value = m
          }
          const opts = res.cfg_summary.options || {}
          if (opts.port0_ip) form.port0_ip = opts.port0_ip
          if (opts.port0_gw) form.port0_gw = opts.port0_gw
          if (opts.port0_vlan) form.port0_vlan = String(opts.port0_vlan)
          if (opts.port0_gw_mac) form.port0_gw_mac = opts.port0_gw_mac
          if (opts.port1_ip) form.port1_ip = opts.port1_ip
          if (opts.port1_gw) form.port1_gw = opts.port1_gw
          if (opts.port1_vlan) form.port1_vlan = String(opts.port1_vlan)
          if (opts.port1_gw_mac) form.port1_gw_mac = opts.port1_gw_mac
          if (opts.cores) form.cores = Number(opts.cores)
          if (opts.stack !== undefined && opts.stack !== null) form.stack = String(opts.stack)
        }
      }
    }
  } catch (err: any) {
    toast.error(err.message || '加载网口状态失败')
  } finally {
    loading.value = false
  }
}

function selectPort(port: NicPort) {
  if (port.allocated_by && port.allocated_by !== auth.username) {
    toast.error(`网口 ${port.name} 已被 ${port.allocated_by} 占用`)
    return
  }
  const pairPort = portMap.value[port.pair]
  if (!pairPort) {
    toast.error(`网口 ${port.name} 尚未配置配对口，请联系管理员在布局中设置配对关系`)
    return
  }
  if (pairPort.allocated_by && pairPort.allocated_by !== auth.username) {
    toast.error(`配对网口 ${pairPort.name} 已被 ${pairPort.allocated_by} 占用`)
    return
  }

  if (selectedPair.value && selectedPair.value[0] === port.name && selectedPair.value[1] === pairPort.name) {
    selectedPair.value = null
  } else {
    selectedPair.value = [port.name, pairPort.name]
  }
}

function clearSelection() {
  selectedPair.value = null
  previewYaml.value = ''
  dutRoutes.value = []
  previewError.value = ''
}

function goToConfigTab() {
  if (!selectedPair.value) return
  activeTab.value = 'config'
  updatePreview()
}

function applyPreset(preset: RoutePreset) {
  netMode.value = 'l3'
  form.port0_ip = preset.port0_ip
  form.port0_gw = preset.port0_gw
  form.port1_ip = preset.port1_ip
  form.port1_gw = preset.port1_gw
  form.port0_vlan = preset.port0_vlan ? String(preset.port0_vlan) : ''
  form.port1_vlan = preset.port1_vlan ? String(preset.port1_vlan) : ''
}

async function updatePreview() {
  if (!selectedPair.value) {
    previewYaml.value = ''
    dutRoutes.value = []
    previewError.value = ''
    return
  }
  try {
    const res = await apiJson<any>('/api/nics/preview-cfg', {
      method: 'POST',
      body: JSON.stringify({
        port1: selectedPair.value[0],
        port2: selectedPair.value[1],
        net_mode: netMode.value,
        options: buildOptionsPayload(),
      }),
    })
    if (res.success) {
      previewYaml.value = res.yaml
      dutRoutes.value = res.dut_routes || []
      previewError.value = ''
    } else {
      previewError.value = res.error || '配置校验失败'
    }
  } catch (err: any) {
    previewError.value = err.message || '预览失败'
  }
}

const is1gSelected = computed(() => Boolean(selectedPortObjs.value && selectedPortObjs.value[0].speed_gb <= 1))

watch(selectedPortObjs, (objs) => {
  if (objs && objs[0].speed_gb <= 1 && form.cores !== 1) {
    form.cores = 1
  }
})

watch([selectedPair, netMode, () => ({ ...form })], () => {
  updatePreview()
}, { deep: true })

async function prepareAndBind() {
  if (!selectedPair.value) return
  submitting.value = true
  try {
    const res = await apiJson<any>('/api/nics/prepare', {
      method: 'POST',
      body: JSON.stringify({
        port1: selectedPair.value[0],
        port2: selectedPair.value[1],
        net_mode: netMode.value,
        options: buildOptionsPayload(),
      }),
    })
    if (res.success) {
      toast.success(res.message, {
        steps: res.steps,
        action: { label: '[ 立即前往打流 ]', to: '/trex' },
        duration: 5000,
      })
      await loadNics()
      await auth.fetchMe(true)
      activeTab.value = 'current'
    } else {
      toast.error(res.error || '绑定失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络请求失败')
  } finally {
    submitting.value = false
  }
}

async function releaseMyPorts() {
  submitting.value = true
  try {
    const res = await apiJson<any>('/api/nics/release', { method: 'POST' })
    if (res.success) {
      toast.success(res.message, { steps: res.steps })
      selectedPair.value = null
      await loadNics()
      await auth.fetchMe(true)
    } else {
      toast.error(res.error || '释放失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络请求失败')
  } finally {
    submitting.value = false
  }
}

async function adminResetPair(port1: string, port2: string, action: 'kernel' | 'dpdk' = 'kernel') {
  submitting.value = true
  try {
    const res = await apiJson<any>('/api/nics/admin/reset', {
      method: 'POST',
      body: JSON.stringify({ port1, port2, action }),
    })
    if (res.success) {
      toast.success(res.message, { steps: res.steps })
      await loadNics()
      await auth.fetchMe(true)
    } else {
      toast.error(res.error || '操作失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络请求失败')
  } finally {
    submitting.value = false
  }
}

async function fixEnvironment() {
  envFixing.value = true
  try {
    const res = await apiJson<any>('/api/nics/ensure-env', { method: 'POST' })
    if (res.success) {
      toast.success(res.message, { steps: res.steps })
      await loadNics()
    } else {
      toast.error(res.error || '环境修复失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络请求失败')
  } finally {
    envFixing.value = false
  }
}

// ============================================================
// 管理员机箱布局编排 + 一键识别网卡 + 拖拽交互逻辑
// ============================================================

const placedPciSet = computed(() => {
  const set = new Set<string>()
  for (const r of editRows.value) {
    for (const s of r.slots) {
      for (const p of s.ports) {
        if (p.pci) set.add(p.pci)
      }
    }
  }
  return set
})

const unplacedNics = computed(() => discoveredNics.value.filter((n) => !placedPciSet.value.has(n.pci)))

const allPlacedPorts = computed(() => {
  const list: EditablePort[] = []
  for (const r of editRows.value) {
    for (const s of r.slots) {
      for (const p of s.ports) list.push(p)
    }
  }
  return list
})

const activeEditingPort = computed(() => {
  if (!activeEditTarget.value) return null
  const { rowIdx, slotIdx, position } = activeEditTarget.value
  const slot = editRows.value[rowIdx]?.slots[slotIdx]
  if (!slot) return null
  return slot.ports.find((p) => p.position === position) || null
})

function syncAdminRowsFromAllNics(items: AdminNicItem[]) {
  adminRows.value = items.map((item) => ({
    pci: item.pci,
    name: item.name || item.detected_ifname || item.pci,
    detected_ifname: item.detected_ifname || item.name || item.pci,
    is_management: Boolean(item.is_management),
    pair_pci: item.pair_pci || '',
    raw: item,
  }))
}

function toggleAdminManagement(row: { pci: string; name: string; is_management: boolean; pair_pci: string; raw: AdminNicItem }) {
  if (!row.is_management) {
    if (row.raw.allocated_by) {
      toast.error(`网口 ${row.name} (${row.pci}) 当前已被用户 ${row.raw.allocated_by} 占用，无法设为管理口`)
      return
    }
    row.is_management = true
    const oldPartner = row.pair_pci
    row.pair_pci = ''
    if (oldPartner) {
      const pRow = adminRows.value.find((r) => r.pci === oldPartner)
      if (pRow && pRow.pair_pci === row.pci) pRow.pair_pci = ''
    }
    for (const r of adminRows.value) {
      if (r.pair_pci === row.pci) r.pair_pci = ''
    }
  } else {
    const mgmtCount = adminRows.value.filter((r) => r.is_management).length
    if (mgmtCount <= 1) {
      toast.error('至少需要保留一个管理网口')
      return
    }
    row.is_management = false
  }
}

function updateAdminPair(row: { pci: string; is_management: boolean; pair_pci: string }, partnerPci: string) {
  if (row.is_management) return
  const oldPartnerPci = row.pair_pci
  if (oldPartnerPci && oldPartnerPci !== partnerPci) {
    const oldPartner = adminRows.value.find((r) => r.pci === oldPartnerPci)
    if (oldPartner && oldPartner.pair_pci === row.pci) oldPartner.pair_pci = ''
  }

  if (!partnerPci) {
    row.pair_pci = ''
    return
  }

  const newPartner = adminRows.value.find((r) => r.pci === partnerPci)
  if (!newPartner || newPartner.is_management || newPartner.pci === row.pci) return

  if (newPartner.pair_pci && newPartner.pair_pci !== row.pci) {
    const other = adminRows.value.find((r) => r.pci === newPartner.pair_pci)
    if (other && other.pair_pci === newPartner.pci) other.pair_pci = ''
  }

  row.pair_pci = newPartner.pci
  newPartner.pair_pci = row.pci
}

function resetAdminNicName(row: { name: string; detected_ifname: string }) {
  row.name = row.detected_ifname
}

async function saveAdminNicConfig(modeOverride?: 'auto' | 'manual') {
  savingAdminNicCfg.value = true
  try {
    const targetMode: 'auto' | 'manual' = modeOverride || 'manual'
    const mgmtPcis = adminRows.value.filter((r) => r.is_management).map((r) => r.pci)
    if (targetMode === 'manual' && mgmtPcis.length === 0) {
      toast.error('手动模式下至少需要保留一个管理网口')
      return
    }

    const nameOverrides: Record<string, string> = {}
    const pairOverrides: Record<string, string> = {}
    for (const r of adminRows.value) {
      const trimmed = r.name.trim()
      if (!trimmed) {
        toast.error(`网口 ${r.pci} 的映射名称不能为空`)
        return
      }
      if (trimmed !== r.detected_ifname) {
        nameOverrides[r.pci] = trimmed
      }
      if (!r.is_management && r.pair_pci) {
        pairOverrides[r.pci] = r.pair_pci
      }
    }

    const res = await apiJson<any>('/api/nics/admin/config', {
      method: 'POST',
      body: JSON.stringify({
        management_mode: targetMode,
        management_pcis: mgmtPcis,
        name_overrides: nameOverrides,
        pair_overrides: pairOverrides,
      }),
    })
    if (res.success) {
      discoveredNics.value = res.nics || []
      allNics.value = res.all_nics || []
      managementNics.value = res.management_nics || []
      managementMode.value = res.management_mode === 'manual' ? 'manual' : 'auto'
      syncAdminRowsFromAllNics(allNics.value)
      if (res.rows) {
        rows.value = res.rows
        editRows.value = res.rows.map((r: NicRow) => ({
          id: r.id,
          title: r.title,
          slots: r.slots.map((s) => ({
            id: s.id,
            title: s.title,
            type: s.type,
            cols: s.cols || 4,
            row_count: s.row_count || (s.layout === 'dual-row' ? 2 : 1),
            special: Boolean(s.special),
            ports: s.ports.map((p, idx) => ({
              name: p.name,
              pair: p.pair || '',
              label: p.label || '',
              pci: p.pci,
              media_type: p.media_type === 'optical' ? 'optical' : 'electrical',
              speed_gb: p.speed_gb || 1,
              position: p.position !== undefined ? p.position : idx,
            })),
          })),
        }))
      }
      if (res.allocation_list) allocationList.value = res.allocation_list
      toast.success(
        targetMode === 'auto'
          ? '已恢复自动识别管理口模式，并刷新全部网卡状态'
          : (res.message || '网卡映射、配对与管理口配置已保存并生效')
      )
      await loadNics()
    } else {
      toast.error(res.error || '保存失败')
    }
  } catch (err: any) {
    toast.error(err.message || '保存失败')
  } finally {
    savingAdminNicCfg.value = false
  }
}

async function discoverNics(showToast = true) {
  discovering.value = true
  try {
    const res = await apiJson<any>('/api/nics/discover', { method: 'POST' })
    if (res.success) {
      discoveredNics.value = res.nics || []
      allNics.value = res.all_nics || []
      managementNics.value = res.management_nics || []
      managementMode.value = res.management_mode === 'manual' ? 'manual' : 'auto'
      syncAdminRowsFromAllNics(allNics.value)
      if (showToast) {
        const mgmtNames = managementNics.value.map((m) => `${m.name}(${m.pci})`).join(', ')
        toast.success(
          `扫描完成：共 ${allNics.value.length || discoveredNics.value.length} 张物理网卡，其中可用测试口 ${discoveredNics.value.length} 个` +
          (mgmtNames ? `（当前管理口: ${mgmtNames}）` : '')
        )
      }
    } else {
      toast.error(res.error || '网卡识别失败')
    }
  } catch (err: any) {
    toast.error(err.message || '请求失败')
  } finally {
    discovering.value = false
  }
}

async function enterEditorMode() {
  editChassisName.value = chassisName.value
  editRows.value = rows.value.map((r) => ({
    id: r.id,
    title: r.title,
    slots: r.slots.map((s) => ({
      id: s.id,
      title: s.title,
      type: s.type,
      cols: s.cols || 4,
      row_count: s.row_count || (s.layout === 'dual-row' ? 2 : 1),
      special: Boolean(s.special),
      ports: s.ports.map((p, idx) => ({
        name: p.name,
        pair: p.pair || '',
        label: p.label || '',
        pci: p.pci,
        media_type: p.media_type === 'optical' ? 'optical' : 'electrical',
        speed_gb: p.speed_gb || 1,
        position: p.position !== undefined ? p.position : idx,
      })),
    })),
  }))
  activeEditTarget.value = null
  adminTab.value = 'nics'
  editorMode.value = true
  await discoverNics(false)
}

function exitEditorMode() {
  editorMode.value = false
  activeEditTarget.value = null
}

function addEditRow() {
  const idx = editRows.value.length + 1
  editRows.value.push({
    id: `row_${Date.now()}`,
    title: `第 ${idx} 排面板`,
    slots: [],
  })
}

function removeEditRow(rowIdx: number) {
  editRows.value.splice(rowIdx, 1)
  activeEditTarget.value = null
}

function addEditSlot(rowIdx: number, presetType: 'optical' | 'electrical' | 'empty' = 'electrical') {
  const row = editRows.value[rowIdx]
  if (!row) return
  const sIdx = row.slots.length + 1
  row.slots.push({
    id: `slot_${Date.now()}_${sIdx}`,
    title: presetType === 'optical' ? `光口卡 #${sIdx}` : presetType === 'empty' ? `预留空槽 #${sIdx}` : `电口卡 #${sIdx}`,
    type: presetType,
    cols: 4,
    row_count: presetType === 'electrical' ? 2 : 1,
    special: false,
    ports: [],
  })
}

function removeEditSlot(rowIdx: number, slotIdx: number) {
  editRows.value[rowIdx]?.slots.splice(slotIdx, 1)
  activeEditTarget.value = null
}

function getEditCellPort(slot: EditableSlot, pos: number): EditablePort | null {
  return slot.ports.find((p) => p.position === pos) || null
}

function onDragStartPool(nic: DiscoveredNic) {
  dragPayload.value = { kind: 'pool', nic }
}

function onDragStartSlot(rowIdx: number, slotIdx: number, position: number) {
  dragPayload.value = { kind: 'slot', fromRowIdx: rowIdx, fromSlotIdx: slotIdx, fromPosition: position }
}

function onDropToSlotCell(targetRowIdx: number, targetSlotIdx: number, targetPos: number) {
  const payload = dragPayload.value
  dragPayload.value = null
  if (!payload) return

  const targetSlot = editRows.value[targetRowIdx]?.slots[targetSlotIdx]
  if (!targetSlot) return

  if (payload.kind === 'pool' && payload.nic) {
    const nic = payload.nic
    const existingIdx = targetSlot.ports.findIndex((p) => p.position === targetPos)
    const media: 'optical' | 'electrical' =
      targetSlot.type === 'optical' ? 'optical' :
      targetSlot.type === 'electrical' ? 'electrical' :
      (nic.media_type === 'optical' ? 'optical' : 'electrical')

    const newPort: EditablePort = {
      name: nic.name,
      pair: nic.pair_name || '',
      label: String(targetPos + 1),
      pci: nic.pci,
      media_type: media,
      speed_gb: nic.speed_gb || 1,
      position: targetPos,
    }
    if (existingIdx !== -1) {
      targetSlot.ports.splice(existingIdx, 1, newPort)
    } else {
      targetSlot.ports.push(newPort)
    }
    activeEditTarget.value = { rowIdx: targetRowIdx, slotIdx: targetSlotIdx, position: targetPos }
    return
  }

  if (
    payload.kind === 'slot' &&
    payload.fromRowIdx !== undefined &&
    payload.fromSlotIdx !== undefined &&
    payload.fromPosition !== undefined
  ) {
    if (
      payload.fromRowIdx === targetRowIdx &&
      payload.fromSlotIdx === targetSlotIdx &&
      payload.fromPosition === targetPos
    ) {
      return
    }
    const sourceSlot = editRows.value[payload.fromRowIdx]?.slots[payload.fromSlotIdx]
    if (!sourceSlot) return
    const srcIdx = sourceSlot.ports.findIndex((p) => p.position === payload.fromPosition)
    if (srcIdx === -1) return
    const srcPort = sourceSlot.ports[srcIdx]

    const dstIdx = targetSlot.ports.findIndex((p) => p.position === targetPos)
    const dstPort = dstIdx !== -1 ? targetSlot.ports[dstIdx] : null

    if (dstPort) {
      const updatedSrc: EditablePort = { ...dstPort, position: payload.fromPosition! }
      const updatedDst: EditablePort = { ...srcPort, position: targetPos }
      if (sourceSlot === targetSlot) {
        sourceSlot.ports.splice(srcIdx, 1, updatedSrc)
        sourceSlot.ports.splice(dstIdx, 1, updatedDst)
      } else {
        sourceSlot.ports.splice(srcIdx, 1, updatedSrc)
        targetSlot.ports.splice(dstIdx, 1, updatedDst)
      }
    } else {
      sourceSlot.ports.splice(srcIdx, 1)
      targetSlot.ports.push({ ...srcPort, position: targetPos })
    }
    activeEditTarget.value = { rowIdx: targetRowIdx, slotIdx: targetSlotIdx, position: targetPos }
  }
}

function onDropToPool() {
  const payload = dragPayload.value
  dragPayload.value = null
  if (!payload || payload.kind !== 'slot') return
  if (payload.fromRowIdx === undefined || payload.fromSlotIdx === undefined || payload.fromPosition === undefined) return
  removePortFromCell(payload.fromRowIdx, payload.fromSlotIdx, payload.fromPosition)
}

function removePortFromCell(rowIdx: number, slotIdx: number, pos: number) {
  const slot = editRows.value[rowIdx]?.slots[slotIdx]
  if (!slot) return
  const idx = slot.ports.findIndex((p) => p.position === pos)
  if (idx === -1) return
  const removed = slot.ports[idx]
  slot.ports.splice(idx, 1)
  for (const p of allPlacedPorts.value) {
    if (p.pair === removed.name) p.pair = ''
  }
  if (
    activeEditTarget.value?.rowIdx === rowIdx &&
    activeEditTarget.value?.slotIdx === slotIdx &&
    activeEditTarget.value?.position === pos
  ) {
    activeEditTarget.value = null
  }
}

function autoPairSlotPorts(rowIdx: number, slotIdx: number, mode: 'horizontal' | 'vertical') {
  const slot = editRows.value[rowIdx]?.slots[slotIdx]
  if (!slot) return
  const byPos = new Map<number, EditablePort>()
  slot.ports.forEach((p) => byPos.set(p.position, p))
  const cols = slot.cols
  const rowCount = slot.row_count

  if (mode === 'horizontal') {
    for (let r = 0; r < rowCount; r++) {
      for (let c = 0; c + 1 < cols; c += 2) {
        const a = byPos.get(r * cols + c)
        const b = byPos.get(r * cols + c + 1)
        if (a && b) {
          a.pair = b.name
          b.pair = a.name
        }
      }
    }
  } else {
    for (let r = 0; r + 1 < rowCount; r += 2) {
      for (let c = 0; c < cols; c++) {
        const a = byPos.get(r * cols + c)
        const b = byPos.get((r + 1) * cols + c)
        if (a && b) {
          a.pair = b.name
          b.pair = a.name
        }
      }
    }
  }
  toast.success(`已按${mode === 'horizontal' ? '横向相邻' : '上下对应'}完成槽位「${slot.title}」的自动配对`)
}

function updateActivePortPair(newPairName: string) {
  const cur = activeEditingPort.value
  if (!cur) return
  for (const p of allPlacedPorts.value) {
    if (p.pair === cur.name || (cur.pair && p.name === cur.pair)) {
      p.pair = ''
    }
  }
  cur.pair = newPairName
  if (newPairName) {
    const target = allPlacedPorts.value.find((p) => p.name === newPairName)
    if (target) target.pair = cur.name
  }
}

function autoGenerateRecommendedLayout() {
  if (!discoveredNics.value.length) return
  const optical = discoveredNics.value.filter((n) => n.media_type === 'optical')
  const electrical = discoveredNics.value.filter((n) => n.media_type !== 'optical')
  const slots: EditableSlot[] = []

  if (optical.length) {
    const cols = Math.min(8, Math.max(2, optical.length))
    slots.push({
      id: 'slot_optical',
      title: `光口网卡 (${optical.length}口 SFP+)`,
      type: 'optical',
      cols,
      row_count: 1,
      special: false,
      ports: optical.map((n, i) => ({
        name: n.name,
        pair: optical[i % 2 === 0 ? i + 1 : i - 1]?.name || '',
        label: String(i + 1),
        pci: n.pci,
        media_type: 'optical',
        speed_gb: n.speed_gb || 10,
        position: i,
      })),
    })
  }

  if (electrical.length) {
    const useDualRow = electrical.length >= 6
    const cols = useDualRow ? Math.ceil(electrical.length / 2) : Math.max(2, electrical.length)
    const rowCount = useDualRow ? 2 : 1
    slots.push({
      id: 'slot_electrical',
      title: `电口网卡 (${electrical.length}口 RJ45)`,
      type: 'electrical',
      cols,
      row_count: rowCount,
      special: useDualRow,
      ports: electrical.map((n, i) => ({
        name: n.name,
        pair: electrical[i % 2 === 0 ? i + 1 : i - 1]?.name || '',
        label: String(i + 1),
        pci: n.pci,
        media_type: 'electrical',
        speed_gb: n.speed_gb || 1,
        position: i,
      })),
    })
  }

  editRows.value = [
    {
      id: 'row1',
      title: '设备前面板槽位',
      slots,
    },
  ]
  activeEditTarget.value = null
  toast.success('已根据识别到的硬件自动生成推荐布局，可继续拖动微调或直接点击保存')
}

async function saveLayout() {
  savingLayout.value = true
  try {
    const res = await apiJson<any>('/api/nics/layout', {
      method: 'POST',
      body: JSON.stringify({
        chassis_name: editChassisName.value.trim() || 'TRex 测试设备前面板',
        rows: editRows.value,
      }),
    })
    if (res.success) {
      toast.success(res.message || '机箱布局已保存')
      editorMode.value = false
      await loadNics()
    } else {
      toast.error(res.error || '保存失败')
    }
  } catch (err: any) {
    toast.error(err.message || '保存失败')
  } finally {
    savingLayout.value = false
  }
}

async function blinkPort(portOrPci: string) {
  blinkingPort.value = portOrPci
  try {
    const res = await apiJson<any>('/api/nics/blink', {
      method: 'POST',
      body: JSON.stringify({ port: portOrPci, seconds: 5 }),
    })
    if (res.success) {
      toast.success(res.message)
    } else {
      toast.error(res.error || '闪灯定位失败')
    }
  } catch (err: any) {
    toast.error(err.message || '请求失败')
  } finally {
    setTimeout(() => {
      if (blinkingPort.value === portOrPci) blinkingPort.value = null
    }, 1500)
  }
}

onMounted(() => {
  loadNics().then(() => updatePreview())
  pollTimer = window.setInterval(() => {
    if (!editorMode.value) loadNics()
  }, 5000)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
  <div class="space-y-6">
    <!-- 顶部像素环境状态条 -->
    <div class="px-card p-3.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="px-section-title flex items-center gap-1.5 mr-1">
          <Cpu class="w-4 h-4 px-icon" />
          [ DPDK 环境状态 ]
        </span>
        <template v-if="environment">
          <span class="px-tag" :class="environment.hugepages_ok ? 'px-tag-green' : 'px-tag-red'">
            大页内存 {{ environment.hugepages_free }}/{{ environment.hugepages_total }}
          </span>
          <span class="px-tag" :class="environment.vfio_loaded ? 'px-tag-green' : 'px-tag-yellow'">
            vfio-pci {{ environment.vfio_loaded ? '正常' : '未加载' }}
          </span>
          <span class="px-tag" :class="environment.uio_loaded ? 'px-tag-green' : 'px-tag-yellow'">
            uio_pci {{ environment.uio_loaded ? '正常' : '未加载' }}
          </span>
          <span class="px-tag" :class="environment.nm_unmanaged_configured ? 'px-tag-green' : 'px-tag-yellow'">
            NM 隔离 {{ environment.nm_unmanaged_configured ? '正常' : '未配置' }}
          </span>
        </template>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          v-if="!editorMode"
          @click="loadNics"
          class="px-btn px-3 py-1.5 text-xs"
        >
          <RefreshCw class="w-3.5 h-3.5 px-icon" />
          [ 刷新链路 ]
        </button>
        <button
          v-if="auth.isAdmin && !editorMode"
          @click="fixEnvironment"
          :disabled="envFixing"
          class="px-btn px-btn-cyan px-3 py-1.5 text-xs"
        >
          <Wrench class="w-3.5 h-3.5 px-icon" />
          {{ envFixing ? '[ 正在自愈... ]' : '[ 环境自愈 ]' }}
        </button>
        <button
          v-if="auth.isAdmin && !editorMode"
          @click="enterEditorMode"
          class="px-btn px-btn-yellow px-3.5 py-1.5 text-xs"
        >
          <LayoutGrid class="w-3.5 h-3.5 px-icon" />
          [ 管理员：机箱布局与网卡识别 ]
        </button>
        <button
          v-if="editorMode"
          @click="exitEditorMode"
          class="px-btn px-3.5 py-1.5 text-xs"
        >
          <ArrowLeft class="w-3.5 h-3.5 px-icon" />
          [ 返回仿真面板 ]
        </button>
      </div>
    </div>

    <!-- ====================================================================== -->
    <!-- 模式 A：管理员「网卡总览/管理口/配对 + 拖拽编排仿真机箱」工作台          -->
    <!-- ====================================================================== -->
    <template v-if="editorMode && auth.isAdmin">
      <!-- 管理员子页签切换栏 -->
      <div class="px-card p-2 grid grid-cols-1 sm:grid-cols-2 gap-2">
        <button
          type="button"
          @click="adminTab = 'nics'"
          class="px-3 py-2.5 border-2 font-mono text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="adminTab === 'nics'
            ? 'bg-[#2E2510] border-[#FFD166] text-[#FFD166] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#4A5B73]'"
        >
          <ShieldCheck class="w-4 h-4 px-icon shrink-0" />
          <span>[ 网卡总览 // 管理口与配对设置 ]</span>
          <span class="px-tag px-tag-cyan text-[10px]! px-1.5! py-0!">{{ adminRows.length }} 口</span>
        </button>

        <button
          type="button"
          @click="adminTab = 'layout'"
          class="px-3 py-2.5 border-2 font-mono text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="adminTab === 'layout'
            ? 'bg-[#2E2510] border-[#FFD166] text-[#FFD166] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#4A5B73]'"
        >
          <LayoutGrid class="w-4 h-4 px-icon shrink-0" />
          <span>[ 仿真机箱布局编排 ]</span>
        </button>
      </div>

      <!-- 子页签 1：全量网卡管理（管理口标记 / enpxxx ↔ PCI 映射 / 双向配对） -->
      <div v-if="adminTab === 'nics'" class="px-card-accent border-[#FFD166]!">
        <div class="px-card-head">
          <div class="flex flex-wrap items-center gap-2.5">
            <span class="px-section-title text-[#FFD166]!">[ 全部物理网卡 // 管理口定义、名称映射与配对 ]</span>
            <span class="px-tag" :class="managementMode === 'manual' ? 'px-tag-green' : 'px-tag-cyan'">
              {{ managementMode === 'manual' ? '模式：手动指定管理口' : '模式：自动识别管理口' }}
            </span>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              :disabled="discovering"
              @click="discoverNics(true)"
              class="px-btn px-btn-cyan px-3 py-1.5 text-xs"
            >
              <ScanSearch class="w-3.5 h-3.5 px-icon" />
              {{ discovering ? '[ 正在扫描... ]' : '[ 一键扫描全部网卡 ]' }}
            </button>
            <button
              type="button"
              :disabled="savingAdminNicCfg"
              @click="saveAdminNicConfig('auto')"
              class="px-btn px-3 py-1.5 text-xs"
            >
              <RotateCcw class="w-3.5 h-3.5 px-icon" />
              [ 恢复自动识别管理口 ]
            </button>
            <button
              type="button"
              :disabled="savingAdminNicCfg"
              @click="saveAdminNicConfig('manual')"
              class="px-btn px-btn-green-solid px-4 py-1.5 text-xs"
            >
              <Save class="w-3.5 h-3.5 px-icon" />
              {{ savingAdminNicCfg ? '[ 正在保存... ]' : '[ 保存网卡与管理口配置 ]' }}
            </button>
          </div>
        </div>

        <div class="p-4 space-y-4">
          <div class="px-inset p-3 text-xs font-mono text-[#8B9BB4] flex flex-wrap items-center gap-2">
            <span class="px-tag px-tag-yellow">说明</span>
            <span>
              手动指定管理口并保存后，即使测试口误接到带 DHCP 的设备也不会被误判为管理口。
              修改「网口映射名」可自定义显示名 ↔ PCI 对应关系（底层仍按真实 PCI 与内核名操作）；选择「配对网卡」会自动建立双向 1:1 绑定。
            </span>
          </div>

          <div class="overflow-x-auto border-2 border-[#303B4C]">
            <table class="px-table w-full text-xs">
              <thead>
                <tr>
                  <th class="text-left">PCI / 硬件型号</th>
                  <th class="text-left">系统识别名 / MAC / IP</th>
                  <th class="text-left">驱动 / 状态</th>
                  <th class="text-center">管理口标记</th>
                  <th class="text-left">网口映射名 (enpxxx ↔ PCI)</th>
                  <th class="text-left">配对网卡（双向）</th>
                  <th class="text-center">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!adminRows.length">
                  <td colspan="7" class="text-center py-8 font-mono text-[#8B9BB4]">
                    暂未扫描到网卡，请点击右上角 [ 一键扫描全部网卡 ]
                  </td>
                </tr>
                <tr
                  v-for="row in adminRows"
                  :key="row.pci"
                  :class="row.is_management ? 'bg-[#12261C]/60' : ''"
                >
                  <td class="align-middle whitespace-nowrap">
                    <div class="flex items-center gap-1.5">
                      <span class="font-mono font-bold text-[#29D9FF]">{{ row.pci }}</span>
                      <span
                        class="px-tag text-[10px]! px-1.5! py-0!"
                        :class="row.raw.media_type === 'optical' ? 'px-tag-cyan' : 'px-tag-yellow'"
                      >
                        {{ row.raw.media_type === 'optical' ? '光口' : '电口' }} {{ row.raw.speed_gb }}G
                      </span>
                    </div>
                    <div class="text-[11px] text-[#8B9BB4] mt-0.5 max-w-[230px] truncate" :title="row.raw.model">
                      {{ row.raw.model || '-' }}
                    </div>
                  </td>

                  <td class="align-middle">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="font-mono text-[#E6EDF3]">{{ row.detected_ifname }}</span>
                      <span v-if="row.raw.auto_is_management" class="px-tag px-tag-yellow text-[10px]! px-1.5! py-0!">
                        自动探测默认路由
                      </span>
                    </div>
                    <div class="text-[11px] font-mono text-[#8B9BB4] mt-0.5">
                      {{ row.raw.mac || '-' }}
                    </div>
                    <div v-if="row.raw.ipv4_addrs?.length" class="text-[11px] font-mono text-[#39FF88] mt-0.5">
                      {{ row.raw.ipv4_addrs.join(', ') }}
                    </div>
                  </td>

                  <td class="align-middle whitespace-nowrap">
                    <div class="flex items-center gap-1.5">
                      <span
                        class="px-tag text-[10px]! px-1.5! py-0!"
                        :class="row.raw.dpdk_ready ? 'px-tag-cyan' : 'px-tag-gray'"
                      >
                        {{ row.raw.current_driver || '未绑定' }}
                      </span>
                      <span
                        v-if="row.raw.driver_state === 'kernel'"
                        class="px-led"
                        :class="row.raw.link_up ? 'px-led-green' : 'px-led-red'"
                        :title="row.raw.link_up ? '链路已通' : '未插网线'"
                      />
                    </div>
                    <div class="text-[11px] font-mono mt-0.5">
                      <span v-if="row.raw.allocated_by" class="text-[#FFD166]">占用: {{ row.raw.allocated_by }}</span>
                      <span v-else-if="row.raw.placed" class="text-[#39FF88]">已在面板</span>
                      <span v-else class="text-[#8B9BB4]">未上板</span>
                    </div>
                  </td>

                  <td class="align-middle text-center whitespace-nowrap">
                    <button
                      type="button"
                      @click="toggleAdminManagement(row)"
                      class="px-btn px-2.5 py-1 text-[11px]"
                      :class="row.is_management ? 'px-btn-green-solid' : ''"
                    >
                      {{ row.is_management ? '[ ★ 管理口 ]' : '[ 测试口 ]' }}
                    </button>
                  </td>

                  <td class="align-middle min-w-[190px]">
                    <div class="flex items-center gap-1.5">
                      <input
                        v-model="row.name"
                        type="text"
                        placeholder="如 enp143s0f0"
                        class="px-input w-full px-2.5 py-1 text-xs font-mono"
                      />
                      <button
                        v-if="row.name.trim() !== row.detected_ifname"
                        type="button"
                        @click="resetAdminNicName(row)"
                        class="px-btn px-1.5 py-1 text-[10px] shrink-0"
                        title="恢复系统识别名"
                      >
                        还原
                      </button>
                    </div>
                    <div v-if="row.name.trim() !== row.detected_ifname" class="text-[10px] font-mono text-[#FFD166] mt-0.5">
                      原名: {{ row.detected_ifname }}
                    </div>
                  </td>

                  <td class="align-middle min-w-[220px]">
                    <span v-if="row.is_management" class="text-[11px] font-mono text-[#8B9BB4]">
                      管理口不参与配对
                    </span>
                    <select
                      v-else
                      :value="row.pair_pci"
                      @change="updateAdminPair(row, ($event.target as HTMLSelectElement).value)"
                      class="px-select w-full px-2.5 py-1 text-xs font-mono"
                    >
                      <option value="">-- 未配对 --</option>
                      <option
                        v-for="cand in adminRows.filter((c) => !c.is_management && c.pci !== row.pci)"
                        :key="cand.pci"
                        :value="cand.pci"
                      >
                        {{ cand.name }} ({{ cand.pci }} · {{ cand.raw.speed_gb }}G)
                      </option>
                    </select>
                  </td>

                  <td class="align-middle text-center whitespace-nowrap">
                    <button
                      type="button"
                      @click="blinkPort(row.pci)"
                      :disabled="blinkingPort === row.pci || row.raw.dpdk_ready"
                      class="px-btn px-btn-yellow px-2 py-1 text-[11px]"
                      :title="row.raw.dpdk_ready ? 'DPDK 接管态不支持闪灯' : '闪烁网口灯 5 秒定位'"
                    >
                      <Lightbulb class="w-3 h-3 px-icon" />
                      闪灯
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- 子页签 2：原有拖拽编排仿真机箱工作台 -->
      <div v-if="adminTab === 'layout'" class="px-card-accent border-[#FFD166]!">
        <div class="px-card-head">
          <div class="flex flex-wrap items-center gap-3">
            <span class="px-section-title text-[#FFD166]!">[ 机箱物理布局编排 ]</span>
            <input
              v-model="editChassisName"
              type="text"
              placeholder="机箱名称_"
              class="px-input px-3 py-1 text-xs w-52"
            />
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              :disabled="discovering"
              @click="discoverNics(true)"
              class="px-btn px-btn-cyan px-3 py-1.5 text-xs"
            >
              <ScanSearch class="w-3.5 h-3.5 px-icon" />
              {{ discovering ? '[ 正在扫描... ]' : '[ 一键识别网卡 ]' }}
            </button>
            <button
              type="button"
              :disabled="!discoveredNics.length"
              @click="autoGenerateRecommendedLayout"
              class="px-btn px-btn-yellow px-3 py-1.5 text-xs"
            >
              <Sparkles class="w-3.5 h-3.5 px-icon" />
              [ 自动推荐布局 ]
            </button>
            <button
              type="button"
              @click="addEditRow"
              class="px-btn px-3 py-1.5 text-xs"
            >
              <Plus class="w-3.5 h-3.5 px-icon" />
              [ + 添加一排 ]
            </button>
            <button
              type="button"
              :disabled="savingLayout"
              @click="saveLayout"
              class="px-btn px-btn-green-solid px-4 py-1.5 text-xs"
            >
              <Save class="w-3.5 h-3.5 px-icon" />
              {{ savingLayout ? '[ 正在保存... ]' : '[ 保存机箱布局 ]' }}
            </button>
          </div>
        </div>

        <div class="p-5 space-y-5">
          <!-- 管理口安全提示 -->
          <div v-if="managementNics.length" class="px-inset p-3 text-xs font-mono text-[#8B9BB4] flex flex-wrap items-center gap-2">
            <span class="px-tag px-tag-green">受保护管理口</span>
            <span>以下管理网口已自动隔离保护：</span>
            <span v-for="m in managementNics" :key="m.pci" class="px-tag px-tag-cyan">
              {{ m.name }} ({{ m.pci }} · {{ m.ipv4_addrs.join(', ') || '管理口' }})
            </span>
          </div>

          <div class="grid grid-cols-1 xl:grid-cols-12 gap-5">
            <!-- 未摆放网卡池 -->
            <div
              class="xl:col-span-4 px-inset border-2 border-dashed border-[#4A5B73]! p-4 space-y-3"
              @dragover.prevent
              @drop.prevent="onDropToPool"
            >
              <div class="flex items-center justify-between border-b-2 border-[#232C3A] pb-2">
                <span class="text-xs font-mono font-bold text-[#29D9FF]">
                  [ 待摆放网卡池 ({{ unplacedNics.length }}/{{ discoveredNics.length }}) ]
                </span>
                <span class="text-[11px] font-mono text-[#8B9BB4]">拖拽至右侧槽位</span>
              </div>

              <div v-if="unplacedNics.length === 0" class="py-10 text-center text-xs font-mono text-[#8B9BB4]">
                所有已识别测试网卡均已摆放；<br />将右侧孔位拖回此处或点右上角 × 可移出。
              </div>

              <div class="space-y-2 max-h-[520px] overflow-y-auto pr-1">
                <div
                  v-for="nic in unplacedNics"
                  :key="nic.pci"
                  draggable="true"
                  @dragstart="onDragStartPool(nic)"
                  class="p-2.5 bg-[#161B22] border-2 border-[#303B4C] hover:border-[#29D9FF] cursor-grab active:cursor-grabbing flex items-center justify-between gap-2 shadow-[2px_2px_0_#05070A]"
                >
                  <div class="flex items-center gap-2.5 min-w-0">
                    <img
                      :src="portImageUrl(nic.media_type)"
                      alt=""
                      class="w-9 h-9 object-cover border-2 border-[#4A5B73] shrink-0"
                    />
                    <div class="min-w-0">
                      <div class="flex items-center gap-1.5">
                        <span class="font-mono text-xs font-bold text-[#E6EDF3]">{{ nic.name }}</span>
                        <span
                          class="px-tag"
                          :class="nic.media_type === 'optical' ? 'px-tag-cyan' : 'px-tag-yellow'"
                        >
                          {{ nic.media_type === 'optical' ? '光口' : '电口' }} {{ nic.speed_gb }}G
                        </span>
                        <span v-if="nic.link_up" class="px-led px-led-green" title="已插网线" />
                      </div>
                      <div class="text-[11px] font-mono text-[#8B9BB4] truncate mt-0.5">
                        PCI {{ nic.pci }} · {{ nic.mac || '-' }}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    @click.stop="blinkPort(nic.pci)"
                    :disabled="blinkingPort === nic.pci"
                    class="px-btn px-btn-yellow shrink-0 px-2 py-1 text-[11px]"
                  >
                    <Lightbulb class="w-3 h-3 px-icon" />
                    闪灯
                  </button>
                </div>
              </div>
            </div>

            <!-- 可拖拽仿真机箱画布 -->
            <div class="xl:col-span-8 space-y-4">
              <div
                v-for="(row, rIdx) in editRows"
                :key="row.id"
                class="px-inset p-4 space-y-4"
              >
                <div class="flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#232C3A] pb-3">
                  <input
                    v-model="row.title"
                    type="text"
                    class="px-input px-3 py-1 text-xs font-bold text-[#29D9FF]! w-52"
                  />
                  <div class="flex flex-wrap items-center gap-2 text-xs">
                    <button @click="addEditSlot(rIdx, 'optical')" class="px-btn px-btn-cyan px-2.5 py-1 text-[11px]">[ + 光口卡 ]</button>
                    <button @click="addEditSlot(rIdx, 'electrical')" class="px-btn px-btn-yellow px-2.5 py-1 text-[11px]">[ + 电口卡 ]</button>
                    <button @click="addEditSlot(rIdx, 'empty')" class="px-btn px-2.5 py-1 text-[11px]">[ + 空槽 ]</button>
                    <button v-if="editRows.length > 1" @click="removeEditRow(rIdx)" class="px-btn px-btn-red px-2.5 py-1 text-[11px]">[ 删除排 ]</button>
                  </div>
                </div>

                <div class="flex flex-wrap gap-4">
                  <div
                    v-for="(slot, sIdx) in row.slots"
                    :key="slot.id"
                    class="p-3.5 bg-[#161B22] border-2 border-[#303B4C] space-y-3 flex-1 min-w-[290px] shadow-[3px_3px_0_#05070A]"
                  >
                    <div class="flex flex-wrap items-center justify-between gap-2">
                      <input
                        v-model="slot.title"
                        type="text"
                        class="px-input px-2.5 py-1 text-xs w-40"
                      />
                      <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <select v-model="slot.type" class="px-select px-2 py-1">
                          <option value="optical">光口卡</option>
                          <option value="electrical">电口卡</option>
                          <option value="mixed">混合卡</option>
                          <option value="empty">空槽</option>
                        </select>
                        <select v-model.number="slot.cols" class="px-select px-1.5 py-1">
                          <option v-for="c in [1,2,3,4,6,8]" :key="c" :value="c">{{ c }}列</option>
                        </select>
                        <select v-model.number="slot.row_count" class="px-select px-1.5 py-1">
                          <option :value="1">1排</option>
                          <option :value="2">2排</option>
                        </select>
                        <button @click="removeEditSlot(rIdx, sIdx)" class="px-btn px-btn-red px-1.5 py-1" title="删除插槽">
                          <Trash2 class="w-3.5 h-3.5 px-icon" />
                        </button>
                      </div>
                    </div>

                    <div class="flex items-center justify-between text-[11px] font-mono text-[#8B9BB4]">
                      <span>点击编辑属性 / 拖拽互换位置</span>
                      <div class="space-x-1.5">
                        <button type="button" @click="autoPairSlotPorts(rIdx, sIdx, 'horizontal')" class="px-btn px-btn-cyan px-2 py-0.5 text-[10px]">
                          [ 横向配对 ]
                        </button>
                        <button v-if="slot.row_count >= 2" type="button" @click="autoPairSlotPorts(rIdx, sIdx, 'vertical')" class="px-btn px-btn-yellow px-2 py-0.5 text-[10px]">
                          [ 上下配对 ]
                        </button>
                      </div>
                    </div>

                    <div
                      class="grid gap-2.5 p-3 px-inset"
                      :style="{ gridTemplateColumns: `repeat(${slot.cols}, minmax(0, 1fr))` }"
                    >
                      <div
                        v-for="pos in slot.cols * slot.row_count"
                        :key="pos - 1"
                        @dragover.prevent
                        @drop.prevent="onDropToSlotCell(rIdx, sIdx, pos - 1)"
                        @click="getEditCellPort(slot, pos - 1) ? activeEditTarget = { rowIdx: rIdx, slotIdx: sIdx, position: pos - 1 } : null"
                        class="relative border-2 p-1.5 min-h-[78px] flex flex-col items-center justify-center text-center transition-colors"
                        :class="[
                          getEditCellPort(slot, pos - 1)
                            ? activeEditTarget?.rowIdx === rIdx && activeEditTarget?.slotIdx === sIdx && activeEditTarget?.position === pos - 1
                              ? 'bg-[#103244] border-[#29D9FF] cursor-pointer'
                              : 'bg-[#161B22] border-[#4A5B73] hover:border-[#29D9FF] cursor-grab'
                            : 'bg-[#0A0E14] border-dashed border-[#303B4C] text-[#55637A]'
                        ]"
                        :draggable="Boolean(getEditCellPort(slot, pos - 1))"
                        @dragstart="getEditCellPort(slot, pos - 1) ? onDragStartSlot(rIdx, sIdx, pos - 1) : null"
                      >
                        <template v-if="getEditCellPort(slot, pos - 1)">
                          <button
                            type="button"
                            @click.stop="removePortFromCell(rIdx, sIdx, pos - 1)"
                            class="absolute -top-1.5 -right-1.5 w-4 h-4 bg-[#FF4D6D] border border-[#05070A] text-[#05070A] flex items-center justify-center cursor-pointer"
                            title="移回待摆放池"
                          >
                            <X class="w-2.5 h-2.5 px-icon" />
                          </button>
                          <img
                            :src="portImageUrl(getEditCellPort(slot, pos - 1)!.media_type)"
                            alt=""
                            class="w-9 h-9 object-cover border border-[#4A5B73] pointer-events-none"
                          />
                          <div class="mt-1 font-mono text-[10px] font-bold text-[#E6EDF3] truncate w-full">
                            {{ getEditCellPort(slot, pos - 1)!.label || `#${pos}` }}·{{ getEditCellPort(slot, pos - 1)!.name }}
                          </div>
                          <div class="text-[9px] font-mono text-[#8B9BB4] truncate w-full">
                            {{ getEditCellPort(slot, pos - 1)!.pci }}
                            <span v-if="getEditCellPort(slot, pos - 1)!.pair" class="text-[#FFD166]">↔{{ getEditCellPort(slot, pos - 1)!.pair }}</span>
                          </div>
                        </template>
                        <template v-else>
                          <div class="text-[10px] font-mono">槽位 {{ pos }}</div>
                          <div class="text-[9px] font-mono">+ 拖入网卡</div>
                        </template>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 单口属性编辑栏 -->
              <div v-if="activeEditingPort" class="px-inset border-[#29D9FF]! p-4 space-y-3">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="text-xs font-mono font-bold text-[#29D9FF] flex items-center gap-2">
                    <Link2 class="w-4 h-4 px-icon" />
                    [ 端口属性 // {{ activeEditingPort.name }} ({{ activeEditingPort.pci }}) ]
                  </div>
                  <button
                    type="button"
                    @click="blinkPort(activeEditingPort.pci)"
                    class="px-btn px-btn-yellow px-2.5 py-1 text-xs"
                  >
                    <Lightbulb class="w-3.5 h-3.5 px-icon" />
                    [ 闪灯 5s 定位 ]
                  </button>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div>
                    <label class="block text-[#8B9BB4] font-mono mb-1">&gt; 面板丝印名称</label>
                    <input v-model="activeEditingPort.label" type="text" class="px-input w-full px-3 py-1.5" />
                  </div>
                  <div>
                    <label class="block text-[#8B9BB4] font-mono mb-1">&gt; 接口介质类型</label>
                    <select v-model="activeEditingPort.media_type" class="px-select w-full px-3 py-1.5">
                      <option value="optical">光口 (SFP+ / 光纤)</option>
                      <option value="electrical">电口 (RJ45 / 网线)</option>
                    </select>
                  </div>
                  <div>
                    <label class="block text-[#8B9BB4] font-mono mb-1">&gt; 配对端口（双向）</label>
                    <select
                      :value="activeEditingPort.pair"
                      @change="updateActivePortPair(($event.target as HTMLSelectElement).value)"
                      class="px-select w-full px-3 py-1.5"
                    >
                      <option value="">-- 未配对 --</option>
                      <option
                        v-for="cand in allPlacedPorts.filter((p) => p.name !== activeEditingPort?.name && p.speed_gb === activeEditingPort?.speed_gb)"
                        :key="cand.name"
                        :value="cand.name"
                      >
                        {{ cand.name }} ({{ cand.pci }}{{ cand.label ? ` · ${cand.label}` : '' }})
                      </option>
                    </select>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- ====================================================================== -->
    <!-- 模式 B：三页签工作台（TRex 网口面板 / 配置生成 / 当前配置）              -->
    <!-- ====================================================================== -->
    <template v-else>
      <!-- 顶部三块切换栏 -->
      <div class="px-card p-2 grid grid-cols-1 sm:grid-cols-3 gap-2">
        <button
          type="button"
          @click="activeTab = 'panel'"
          class="px-3 py-2.5 border-2 font-mono text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="activeTab === 'panel'
            ? 'bg-[#103244] border-[#29D9FF] text-[#29D9FF] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#4A5B73]'"
        >
          <LayoutGrid class="w-4 h-4 px-icon shrink-0" />
          <span>TRex 网口面板</span>
          <span v-if="selectedPair" class="px-tag px-tag-green text-[10px]! px-1.5! py-0!">已选</span>
        </button>

        <button
          type="button"
          @click="activeTab = 'config'"
          class="px-3 py-2.5 border-2 font-mono text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="activeTab === 'config'
            ? 'bg-[#103244] border-[#29D9FF] text-[#29D9FF] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#4A5B73]'"
        >
          <Sliders class="w-4 h-4 px-icon shrink-0" />
          <span>配置生成</span>
        </button>

        <button
          type="button"
          @click="activeTab = 'current'"
          class="px-3 py-2.5 border-2 font-mono text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="activeTab === 'current'
            ? 'bg-[#103244] border-[#29D9FF] text-[#29D9FF] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] hover:border-[#4A5B73]'"
        >
          <FileCode2 class="w-4 h-4 px-icon shrink-0" />
          <span>当前配置</span>
          <span v-if="userAllocation && cfgSummary?.exists" class="px-led px-led-green" />
        </button>
      </div>

      <!-- 第一部分：TRex 网口面板（仅显示网口选择与选口操作按钮） -->
      <div v-if="activeTab === 'panel'" class="bg-[#161B22] border-2 border-[#4A5B73] shadow-[6px_6px_0_#05070A] overflow-hidden">
        <!-- 机箱顶栏铭牌 -->
        <div class="px-4 sm:px-5 py-3 bg-[#0D1117] border-b-2 border-[#303B4C] flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <span class="px-led px-led-green px-blink" />
            <span class="font-mono text-sm font-bold tracking-wide text-[#E6EDF3]">{{ chassisName }}</span>
          </div>

          <div class="flex flex-wrap items-center gap-3 text-[11px] font-mono text-[#8B9BB4]">
            <span class="flex items-center gap-1.5"><span class="px-led px-led-green" /> 链路已通</span>
            <span class="flex items-center gap-1.5"><span class="px-led px-led-cyan" /> DPDK 接管</span>
            <span class="flex items-center gap-1.5"><span class="w-3 h-3 inline-block bg-[#163B28] border border-[#39FF88]" /> 端口0 (P0)</span>
            <span class="flex items-center gap-1.5"><span class="w-3 h-3 inline-block bg-[#3A2E12] border border-[#FFD166]" /> 端口1 (P1)</span>
            <span class="flex items-center gap-1.5"><span class="w-3 h-3 inline-block bg-[#3D1420] border border-[#FF4D6D]" /> 已占用</span>
          </div>
        </div>

        <!-- 机架耳螺丝 & 前面板网格 -->
        <div class="relative px-2.5 sm:px-9 py-4 sm:py-5">
          <div class="hidden sm:flex flex-col justify-between absolute left-2.5 top-4 bottom-4 w-3">
            <span class="w-3 h-3 bg-[#0A0E14] border-2 border-[#4A5B73]" />
            <span class="w-3 h-3 bg-[#0A0E14] border-2 border-[#4A5B73]" />
          </div>
          <div class="hidden sm:flex flex-col justify-between absolute right-2.5 top-4 bottom-4 w-3">
            <span class="w-3 h-3 bg-[#0A0E14] border-2 border-[#4A5B73]" />
            <span class="w-3 h-3 bg-[#0A0E14] border-2 border-[#4A5B73]" />
          </div>

          <div v-if="loading" class="py-12 flex justify-center">
            <PixelLoader text="正在扫描硬件网卡接口..." />
          </div>

          <div v-else class="space-y-5">
            <div
              v-for="row in rows"
              :key="row.id"
              class="px-inset p-2.5 sm:p-4 space-y-3 min-w-0"
            >
              <div class="text-xs font-mono font-bold tracking-widest text-[#29D9FF] text-center">
                === {{ row.title }} ===
              </div>

              <div class="flex flex-wrap justify-center gap-3 sm:gap-5">
                <div
                  v-for="slot in row.slots"
                  :key="slot.id"
                  class="w-full sm:w-auto max-w-full overflow-hidden p-2.5 sm:p-4 bg-[#161B22] border-2 shadow-[4px_4px_0_#05070A]"
                  :class="slot.special ? 'border-[#FFD166]' : 'border-[#303B4C]'"
                >
                  <div class="flex items-center justify-between gap-2 sm:gap-3 mb-3 pb-2 border-b-2 border-[#232C3A]">
                    <span class="text-xs font-mono font-bold text-[#E6EDF3] truncate">{{ slot.title }}</span>
                    <span
                      class="px-tag shrink-0"
                      :class="slot.type === 'optical' ? 'px-tag-cyan' : slot.type === 'electrical' ? 'px-tag-yellow' : ''"
                    >
                      {{ slot.type === 'optical' ? 'SFP+ 光口' : slot.type === 'electrical' ? 'RJ45 电口' : slot.type === 'mixed' ? '混合口' : '空槽位' }}
                    </span>
                  </div>

                  <div class="overflow-x-auto pb-1">
                    <div
                      class="grid gap-2 sm:gap-3.5"
                      :style="{ gridTemplateColumns: `repeat(${slot.cols || 4}, minmax(52px, 1fr))` }"
                    >
                      <div
                        v-for="cell in getSlotPortsGrid(slot)"
                        :key="cell.position"
                        class="flex flex-col items-center"
                      >
                        <template v-if="cell.port">
                          <button
                            type="button"
                            @click="selectPort(cell.port)"
                            @mouseenter="hoveredPort = cell.port"
                            @mouseleave="hoveredPort = null"
                            class="group relative w-12 h-12 sm:w-14 sm:h-14 border-2 transition-transform duration-75 overflow-hidden bg-[#0A0E14]"
                          :class="{
                            'border-[#39FF88] shadow-[0_0_0_2px_#39FF88,3px_3px_0_#05070A] -translate-y-0.5 cursor-pointer': getPortVisualState(cell.port) === 'primary-selected',
                            'border-[#FFD166] shadow-[0_0_0_2px_#FFD166,3px_3px_0_#05070A] cursor-pointer': getPortVisualState(cell.port) === 'pair-selected',
                            'border-[#FF4D6D] opacity-75 cursor-not-allowed': getPortVisualState(cell.port) === 'occupied',
                            'border-[#4A5B73] hover:border-[#29D9FF] hover:-translate-y-0.5 shadow-[2px_2px_0_#05070A] cursor-pointer': getPortVisualState(cell.port) === 'available',
                          }"
                        >
                          <img
                            :src="portImageUrl(cell.port.media_type)"
                            :alt="cell.port.name"
                            class="w-full h-full object-cover opacity-90 group-hover:opacity-100"
                          />

                          <div
                            v-if="getPortVisualState(cell.port) === 'primary-selected'"
                            class="absolute inset-0 bg-[#39FF88]/20 pointer-events-none"
                          />
                          <div
                            v-else-if="getPortVisualState(cell.port) === 'pair-selected'"
                            class="absolute inset-0 bg-[#FFD166]/20 pointer-events-none"
                          />
                          <div
                            v-else-if="getPortVisualState(cell.port) === 'occupied'"
                            class="absolute inset-0 bg-[#FF4D6D]/35 pointer-events-none"
                          />

                          <!-- 方形硬件 LED -->
                          <span
                            class="px-led absolute top-1 right-1"
                            :class="cell.port.dpdk_ready
                              ? 'px-led-cyan'
                              : cell.port.link_up
                                ? 'px-led-green px-blink'
                                : 'px-led-off'"
                          />

                          <span
                            v-if="getPortVisualState(cell.port) === 'primary-selected'"
                            class="absolute top-0.5 left-0.5 px-1 bg-[#39FF88] text-[#07130D] font-mono text-[10px] font-bold"
                          >
                            P0
                          </span>
                          <span
                            v-else-if="getPortVisualState(cell.port) === 'pair-selected'"
                            class="absolute top-0.5 left-0.5 px-1 bg-[#FFD166] text-[#1A1304] font-mono text-[10px] font-bold"
                          >
                            P1
                          </span>
                          <span
                            v-else-if="getPortVisualState(cell.port) === 'occupied'"
                            class="absolute bottom-0 inset-x-0 bg-[#3D1420] text-[#FF4D6D] font-mono text-[9px] truncate px-0.5 border-t border-[#FF4D6D]"
                          >
                            {{ cell.port.allocated_by }}
                          </span>
                        </button>

                          <div class="mt-1.5 text-center leading-tight">
                            <div class="px-1.5 py-0.5 bg-[#0A0E14] border border-[#303B4C] font-mono text-[10px] font-bold text-[#E6EDF3]">
                              {{ cell.port.label || cell.port.name }}
                            </div>
                            <div class="text-[11px] font-mono text-[#CBD5E1] mt-0.5">{{ cell.port.name }}</div>
                          </div>
                      </template>

                        <template v-else>
                          <div class="w-12 h-12 sm:w-14 sm:h-14 border-2 border-[#232C3A] bg-[#0A0E14] flex items-center justify-center text-[10px] text-[#4A5B73] font-mono">
                            [ ]
                          </div>
                          <div class="mt-1.5 text-[10px] text-[#4A5B73] font-mono">-</div>
                        </template>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 命令行探针条 -->
          <div class="mt-4 px-inset px-4 py-2.5 text-xs font-mono flex flex-wrap items-center justify-between gap-2 min-h-[42px]">
            <template v-if="hoveredPort">
              <div class="flex flex-wrap items-center gap-3">
                <span class="text-[#39FF88] font-bold">&gt; 端口探测 {{ hoveredPort.name }}</span>
                <span class="text-[#8B9BB4]">配对口:<strong class="text-[#FFD166] ml-1">{{ hoveredPort.pair || '无' }}</strong></span>
                <span class="text-[#8B9BB4]">PCI:<strong class="text-[#E6EDF3] ml-1">{{ hoveredPort.pci }}</strong></span>
                <span class="text-[#8B9BB4]">MAC:<strong class="text-[#E6EDF3] ml-1">{{ hoveredPort.mac || '-' }}</strong></span>
                <span class="text-[#8B9BB4]">驱动:<strong class="text-[#29D9FF] ml-1">{{ hoveredPort.current_driver || '未绑定' }}</strong></span>
              </div>
              <div>
                <span v-if="hoveredPort.dpdk_ready" class="px-tag px-tag-cyan">[ DPDK 已接管 ]</span>
                <span v-else-if="hoveredPort.link_up" class="px-tag px-tag-green">[ 链路正常 {{ hoveredPort.link_speed || hoveredPort.speed_gb * 1000 }}M ]</span>
                <span v-else class="px-tag">[ 未插网线 ]</span>
              </div>
            </template>
            <template v-else>
              <span class="text-[#8B9BB4]">&gt; 鼠标悬停查看网卡硬件参数 // 点击任意空闲网口选择成对端口_</span>
            </template>
          </div>
          <!-- 选口状态与操作栏（释放我的网口 / 清空选择 / 生成配置） -->
          <div class="mt-4 px-inset px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <div class="text-xs font-mono">
              <template v-if="selectedPortObjs">
                <span class="text-[#39FF88] font-bold">
                  已选网口对：P0 {{ selectedPortObjs[0].name }} ↔ P1 {{ selectedPortObjs[1].name }}
                </span>
                <span class="text-[#8B9BB4] ml-2">
                  ({{ selectedPortObjs[0].speed_gb }}G · {{ selectedPortObjs[0].media_type === 'optical' ? '光口' : '电口' }})
                </span>
              </template>
              <template v-else-if="userAllocation">
                <span class="text-[#FFD166]">
                  当前未选择网口（已绑定：{{ userAllocation.port1 }} ↔ {{ userAllocation.port2 }}）
                </span>
              </template>
              <template v-else>
                <span class="text-[#8B9BB4]">&gt; 请点击上方仿真机箱中的任意空闲网口进行成对选择_</span>
              </template>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button
                v-if="userAllocation"
                type="button"
                @click="releaseMyPorts"
                :disabled="submitting"
                class="px-btn px-btn-red px-3 py-1.5 text-xs"
              >
                <Trash2 class="w-3.5 h-3.5 px-icon" />
                [ 释放我的网口 ]
              </button>

              <button
                v-if="selectedPair"
                type="button"
                @click="clearSelection"
                class="px-btn px-btn-yellow px-3 py-1.5 text-xs"
              >
                <X class="w-3.5 h-3.5 px-icon" />
                [ 清空选择 ]
              </button>

              <button
                v-if="selectedPair"
                type="button"
                @click="goToConfigTab"
                class="px-btn px-btn-green-solid px-4 py-1.5 text-xs"
              >
                [ 生成配置 ]
                <ArrowRight class="w-3.5 h-3.5 px-icon" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 第二部分：配置生成（网口模式与一键绑定） -->
      <div v-else-if="activeTab === 'config'" class="px-card">
        <div class="px-card-head flex-wrap gap-2">
          <span class="px-section-title">[ 网口模式与一键绑定 ]</span>
          <button
            type="button"
            @click="activeTab = 'panel'"
            class="px-btn px-3 py-1 text-xs"
          >
            <ArrowLeft class="w-3.5 h-3.5 px-icon" />
            [ 返回网口面板 ]
          </button>
        </div>

        <div class="p-5 space-y-5">
          <div class="px-inset p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div v-if="selectedPortObjs" class="space-y-0.5">
              <div class="text-[11px] font-mono text-[#8B9BB4]">
                已选网口对 ({{ selectedPortObjs[0].speed_gb }}G · {{ selectedPortObjs[0].media_type === 'optical' ? '光口' : '电口' }})
              </div>
              <div class="font-mono text-sm font-bold text-[#39FF88]">
                P0: {{ selectedPortObjs[0].name }} ↔ P1: {{ selectedPortObjs[1].name }}
              </div>
            </div>
            <div v-else class="flex flex-wrap items-center justify-between gap-3 w-full">
              <span class="text-xs font-mono text-[#FFD166]">&gt; 当前尚未选择网口对，请先返回「TRex 网口面板」点击选择网口_</span>
              <button
                type="button"
                @click="activeTab = 'panel'"
                class="px-btn px-btn-cyan px-3 py-1.5 text-xs"
              >
                [ 前往 TRex 网口面板 ]
              </button>
            </div>
            <CheckCircle2 v-if="selectedPortObjs" class="w-5 h-5 text-[#39FF88] shrink-0 px-icon" />
          </div>

            <div>
              <label class="block text-xs font-mono text-[#8B9BB4] mb-2">&gt; 转发模式</label>
              <div class="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  @click="netMode = 'l2'"
                  class="py-2 px-2 text-xs font-mono font-bold border-2 cursor-pointer"
                  :class="netMode === 'l2' ? 'bg-[#29D9FF] border-[#9EEBFF] text-[#06131A]' : 'bg-[#0A0E14] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3]'"
                >
                  透明/桥接 (L2)
                </button>
                <button
                  type="button"
                  @click="netMode = 'l3'"
                  class="py-2 px-2 text-xs font-mono font-bold border-2 cursor-pointer"
                  :class="netMode === 'l3' ? 'bg-[#29D9FF] border-[#9EEBFF] text-[#06131A]' : 'bg-[#0A0E14] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3]'"
                >
                  路由 (自动ARP)
                </button>
                <button
                  type="button"
                  @click="netMode = 'l3_static'"
                  class="py-2 px-2 text-xs font-mono font-bold border-2 cursor-pointer"
                  :class="netMode === 'l3_static' ? 'bg-[#29D9FF] border-[#9EEBFF] text-[#06131A]' : 'bg-[#0A0E14] border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3]'"
                >
                  路由 (静态MAC)
                </button>
              </div>
            </div>

            <div v-if="netMode === 'l2'" class="px-inset p-3.5 text-xs text-[#8B9BB4] leading-relaxed">
              【L2 透明模式】自动写入 Port 0 与 Port 1 的硬件 MAC 并互为目的 MAC，适用于网口直连回环或串联透明设备。
            </div>

            <!-- L3 自动 ARP 配置 -->
            <div v-if="netMode === 'l3'" class="space-y-4">
              <div v-if="routePresets.length" class="space-y-1.5">
                <div class="text-xs font-mono text-[#8B9BB4]">&gt; 常用路由预设</div>
                <div class="flex flex-wrap gap-1.5">
                  <button
                    v-for="preset in routePresets"
                    :key="preset.id"
                    type="button"
                    @click="applyPreset(preset)"
                    :title="preset.description"
                    class="px-btn px-data-font px-2.5 py-1 text-[11px]"
                  >
                    {{ preset.name }}
                  </button>
                </div>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div class="px-inset p-3 space-y-2.5">
                  <div class="text-xs font-mono font-bold text-[#29D9FF]">[ 端口 0 // 客户端 ]</div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">接口 IP</label>
                    <input v-model="form.port0_ip" type="text" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">默认网关 (DUT)</label>
                    <input v-model="form.port0_gw" type="text" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">VLAN ID (可选)</label>
                    <input v-model="form.port0_vlan" type="number" min="1" max="4094" placeholder="留空不启用" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                </div>

                <div class="px-inset p-3 space-y-2.5">
                  <div class="text-xs font-mono font-bold text-[#39FF88]">[ 端口 1 // 服务端 ]</div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">接口 IP</label>
                    <input v-model="form.port1_ip" type="text" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">默认网关 (DUT)</label>
                    <input v-model="form.port1_gw" type="text" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                  <div>
                    <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">VLAN ID (可选)</label>
                    <input v-model="form.port1_vlan" type="number" min="1" max="4094" placeholder="留空不启用" class="px-input w-full px-3 py-1.5 text-xs" />
                  </div>
                </div>
              </div>
            </div>

            <!-- L3 静态 MAC 配置 -->
            <div v-if="netMode === 'l3_static'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div class="px-inset p-3 space-y-2.5">
                <div class="text-xs font-mono font-bold text-[#29D9FF]">[ 端口 0 // 客户端 ]</div>
                <div>
                  <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">DUT 网关 MAC</label>
                  <input v-model="form.port0_gw_mac" type="text" placeholder="00:11:22:33:44:55" class="px-input w-full px-3 py-1.5 text-xs" />
                </div>
                <div>
                  <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">VLAN ID (可选)</label>
                  <input v-model="form.port0_vlan" type="number" min="1" max="4094" placeholder="留空不启用" class="px-input w-full px-3 py-1.5 text-xs" />
                </div>
              </div>
              <div class="px-inset p-3 space-y-2.5">
                <div class="text-xs font-mono font-bold text-[#39FF88]">[ 端口 1 // 服务端 ]</div>
                <div>
                  <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">DUT 网关 MAC</label>
                  <input v-model="form.port1_gw_mac" type="text" placeholder="00:11:22:33:44:66" class="px-input w-full px-3 py-1.5 text-xs" />
                </div>
                <div>
                  <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">VLAN ID (可选)</label>
                  <input v-model="form.port1_vlan" type="number" min="1" max="4094" placeholder="留空不启用" class="px-input w-full px-3 py-1.5 text-xs" />
                </div>
              </div>
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">
                  &gt; CPU 核数 (-c)
                  <span v-if="is1gSelected" class="text-[#FFD166]">[1G网卡限定1核]</span>
                </label>
                <select v-model="form.cores" :disabled="is1gSelected" class="px-select w-full px-3 py-1.5 text-xs disabled:opacity-60">
                  <option :value="1">1 核 (推荐)</option>
                  <option :value="2" :disabled="is1gSelected">2 核 (仅 10G)</option>
                  <option :value="3" :disabled="is1gSelected">3 核 (仅 10G)</option>
                </select>
              </div>
              <div>
                <label class="block text-[11px] font-mono text-[#8B9BB4] mb-1">&gt; 协议栈模式</label>
                <select v-model="form.stack" class="px-select w-full px-3 py-1.5 text-xs">
                  <option value="">默认 (legacy)</option>
                  <option value="linux_based">linux_based</option>
                </select>
              </div>
            </div>

            <div v-if="previewError" class="p-3 bg-[#3D1420] border-2 border-[#FF4D6D] text-xs font-mono text-[#FF4D6D]">
              [错误] {{ previewError }}
            </div>

          <button
            type="button"
            :disabled="!selectedPair || submitting || !!previewError"
            @click="prepareAndBind"
            class="px-btn px-btn-green-solid w-full py-3 text-sm"
          >
            <ShieldCheck class="w-4 h-4 px-icon" />
            {{ submitting ? '[ 正在自动配置 DPDK... ]' : '[ 确认 // 一键绑定并自动配置网口 ]' }}
          </button>
        </div>
      </div>

      <!-- 第三部分：当前配置（选择的网口信息 + 配置预览 + 管理员全网口占用） -->
      <div v-else class="space-y-6">
        <!-- 选择的网口信息卡片 -->
        <div class="px-card">
          <div class="px-card-head flex-wrap gap-2">
            <span class="px-section-title">[ 当前网口信息 ]</span>
            <div class="flex flex-wrap items-center gap-2">
              <span
                class="px-tag"
                :class="userAllocation && cfgSummary?.exists ? 'px-tag-green' : selectedPortObjs ? 'px-tag-cyan' : 'px-tag-yellow'"
              >
                <span
                  class="px-led"
                  :class="userAllocation && cfgSummary?.exists ? 'px-led-green' : selectedPortObjs ? 'px-led-cyan' : 'px-led-yellow'"
                />
                {{ userAllocation && cfgSummary?.exists ? '已绑定生效' : selectedPortObjs ? '待绑定预览' : '未配置' }}
              </span>
              <span class="px-tag px-tag-cyan">{{ currentModeLabel }}</span>
            </div>
          </div>

          <div class="p-5">
            <div v-if="currentDisplayPorts" class="space-y-4">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div
                  v-for="(port, idx) in currentDisplayPorts"
                  :key="port.name"
                  class="px-inset p-4 space-y-2 border-2"
                  :class="idx === 0 ? 'border-[#39FF88]!' : 'border-[#FFD166]!'"
                >
                  <div class="flex items-center justify-between gap-2 border-b border-[#232C3A] pb-2">
                    <span class="font-mono text-sm font-bold" :class="idx === 0 ? 'text-[#39FF88]' : 'text-[#FFD166]'">
                      端口 {{ idx }} (P{{ idx }})：{{ port.name }}
                    </span>
                    <span class="px-tag" :class="port.media_type === 'optical' ? 'px-tag-cyan' : 'px-tag-yellow'">
                      {{ port.media_type === 'optical' ? '光口' : '电口' }} · {{ port.speed_gb }}G
                    </span>
                  </div>

                  <div class="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs font-mono">
                    <div class="text-[#8B9BB4]">PCI 地址：<span class="text-[#E6EDF3]">{{ port.pci }}</span></div>
                    <div class="text-[#8B9BB4]">MAC 地址：<span class="text-[#E6EDF3]">{{ port.mac || '-' }}</span></div>
                    <div class="text-[#8B9BB4]">当前驱动：<span class="text-[#29D9FF]">{{ port.current_driver || '未绑定' }}</span></div>
                    <div class="text-[#8B9BB4]">
                      链路状态：
                      <span v-if="port.dpdk_ready" class="text-[#29D9FF]">DPDK 已接管</span>
                      <span v-else-if="port.link_up" class="text-[#39FF88]">链路正常 {{ port.link_speed || port.speed_gb * 1000 }}M</span>
                      <span v-else class="text-[#8B9BB4]">未插网线</span>
                    </div>
                  </div>
                </div>
              </div>

              <div class="px-inset px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs font-mono text-[#8B9BB4]">
                <div class="flex flex-wrap items-center gap-4">
                  <span>CPU 核数：<strong class="text-[#E6EDF3]">{{ form.cores }} 核</strong></span>
                  <span>协议栈：<strong class="text-[#E6EDF3]">{{ form.stack || '默认 (legacy)' }}</strong></span>
                  <span v-if="userAllocation">绑定时间：<strong class="text-[#E6EDF3]">{{ userAllocation.allocated_at }}</strong></span>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    @click="activeTab = 'config'"
                    class="px-btn px-btn-cyan px-3 py-1 text-xs"
                  >
                    [ 修改配置 ]
                  </button>
                  <button
                    v-if="userAllocation && cfgSummary?.exists"
                    type="button"
                    @click="router.push('/trex')"
                    class="px-btn px-btn-green-solid px-3 py-1 text-xs"
                  >
                    <Play class="w-3.5 h-3.5 px-icon" />
                    [ 立即前往打流 ]
                  </button>
                </div>
              </div>
            </div>

            <div v-else class="px-inset py-10 text-center space-y-3">
              <div class="text-xs font-mono text-[#8B9BB4]">&gt; 当前尚未选择或绑定任何网口_</div>
              <button
                type="button"
                @click="activeTab = 'panel'"
                class="px-btn px-btn-cyan px-3.5 py-1.5 text-xs"
              >
                [ 前往 TRex 网口面板选择网口 ]
              </button>
            </div>
          </div>
        </div>

        <!-- 配置预览卡片 -->
        <div class="px-card">
          <div class="px-card-head flex-wrap gap-2">
            <span class="px-section-title">[ 配置预览 // YAML 与对端路由 ]</span>
            <span class="px-tag">/home/{{ auth.username }}/trex_cfg.yaml</span>
          </div>

          <div class="p-5 space-y-4">
            <div v-if="dutRoutes.length" class="px-inset border-[#FFD166]! p-3.5 space-y-2">
              <div class="text-xs font-mono font-bold text-[#FFD166]">[ 对端设备（DUT）路由配置参考 ]</div>
              <div v-for="(hint, i) in dutRoutes" :key="i" class="text-[11px] font-mono text-[#E6EDF3] space-y-0.5">
                <div class="text-[#29D9FF] font-bold">{{ hint.side }}：{{ hint.dut_ip }}</div>
                <div class="text-[#8B9BB4]">{{ hint.route_hint }}</div>
              </div>
            </div>

            <div v-if="previewYaml || cfgSummary?.raw_yaml" class="space-y-1.5">
              <div class="text-xs font-mono text-[#8B9BB4]">
                {{ previewYaml ? '> 待生成的 YAML 配置预览' : '> 当前生效的 trex_cfg.yaml' }}
              </div>
              <pre class="px-inset p-3.5 text-[11px] font-mono text-[#39FF88]/90 overflow-x-auto max-h-96">{{ previewYaml || cfgSummary?.raw_yaml }}</pre>
            </div>
            <div v-else class="px-inset py-12 text-center text-xs font-mono text-[#8B9BB4]">
              &gt; 请先在「TRex 网口面板」选择网口并进入「配置生成」完成配置_
            </div>
          </div>
        </div>

        <!-- 管理员全局占用与驱动复位 Retro Terminal 表 -->
        <div v-if="auth.isAdmin" class="px-card min-w-0 overflow-hidden">
          <div class="px-card-head flex-wrap gap-2">
            <span class="px-section-title text-[#FFD166]!">[ 管理员 // 全网口占用与驱动复位 ]</span>
            <span class="px-tag px-tag-yellow shrink-0">已占用: {{ allocationList.length }}</span>
          </div>

          <div class="p-3 sm:p-4">
            <div v-if="allocationList.length === 0" class="text-xs font-mono text-[#8B9BB4] py-2">
              &gt; 当前暂无网口占用记录_
            </div>
            <div v-else class="overflow-x-auto border-2 border-[#232C3A]">
              <table class="px-table">
                <thead>
                  <tr>
                    <th>网口对</th>
                    <th>占用用户</th>
                    <th>绑定时间</th>
                    <th class="text-right!">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in allocationList" :key="`${item.port1}-${item.port2}`">
                    <td class="text-[#29D9FF] font-bold whitespace-nowrap">{{ item.port1 }} ↔ {{ item.port2 }}</td>
                    <td class="whitespace-nowrap">{{ item.username }}</td>
                    <td class="text-[#8B9BB4] whitespace-nowrap">{{ item.allocated_at }}</td>
                    <td class="text-right">
                      <div class="flex flex-wrap justify-end gap-1.5">
                        <button
                          @click="adminResetPair(item.port1, item.port2, 'dpdk')"
                          class="px-btn px-btn-cyan px-2 py-1 text-[11px] whitespace-nowrap"
                        >
                          [ 重绑 DPDK ]
                        </button>
                        <button
                          @click="adminResetPair(item.port1, item.port2, 'kernel')"
                          class="px-btn px-btn-red px-2 py-1 text-[11px] whitespace-nowrap"
                        >
                          <RotateCcw class="w-3 h-3 px-icon" />
                          [ 强制恢复内核 ]
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
