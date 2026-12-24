export interface UserSession {
  authenticated: boolean
  username: string
  is_admin: boolean
  cfg_exists: boolean
  cfg_summary: CfgSummary | null
}

export interface CfgSummary {
  exists: boolean
  net_mode: 'l2' | 'l3' | 'l3_static' | 'unknown'
  port1?: string
  port2?: string
  interfaces?: string[]
  prefix?: string
  zmq_pub_port?: number
  zmq_rpc_port?: number
  port_bandwidth_gb?: number
  cores?: number
  stack?: string | null
  port_info?: Array<Record<string, any>>
  options?: Record<string, any>
  raw_yaml?: string
}

export interface NicPort {
  name: string
  pair: string
  label: string
  position?: number
  pci: string
  full_pci: string
  mac: string | null
  model: string
  media_type: 'optical' | 'electrical' | 'unknown'
  speed_gb: number
  kernel_driver: string
  current_driver: string | null
  driver_state: 'dpdk' | 'kernel' | 'unbound'
  dpdk_ready: boolean
  iommu_group: number | null
  link_up: boolean | null
  link_speed: number | null
  ipv4_addrs: string[]
  available: boolean
  enabled: boolean
  allocated_by: string | null
  allocated_at: string | null
}

export interface NicSlot {
  id: string
  title: string
  type: 'optical' | 'electrical' | 'mixed' | 'empty'
  layout: string
  cols?: number
  row_count?: number
  special?: boolean
  ports: NicPort[]
}

export interface NicRow {
  id: string
  title: string
  slots: NicSlot[]
}

export interface DiscoveredNic {
  name: string
  detected_ifname?: string
  custom_name?: string
  pci: string
  full_pci: string
  mac: string | null
  model: string
  media_type: 'optical' | 'electrical' | 'unknown'
  speed_gb: number
  kernel_driver: string
  current_driver: string | null
  driver_state: 'dpdk' | 'kernel' | 'unbound'
  dpdk_ready: boolean
  iommu_group: number | null
  link_up: boolean | null
  link_speed: number | null
  ipv4_addrs?: string[]
  is_management?: boolean
  auto_is_management?: boolean
  pair_pci?: string
  pair_name?: string
  placed: boolean
  allocated_by: string | null
}

export interface AdminNicItem {
  name: string
  detected_ifname: string
  custom_name: string
  pci: string
  full_pci: string
  mac: string | null
  model: string
  media_type: 'optical' | 'electrical' | 'unknown'
  speed_gb: number
  kernel_driver: string
  current_driver: string | null
  driver_state: 'dpdk' | 'kernel' | 'unbound'
  dpdk_ready: boolean
  iommu_group: number | null
  link_up: boolean | null
  link_speed: number | null
  ipv4_addrs: string[]
  is_management: boolean
  auto_is_management: boolean
  pair_pci: string
  pair_name: string
  placed: boolean
  allocated_by: string | null
}

export interface DpdkEnvironment {
  hugepages_total: number
  hugepages_free: number
  hugepages_ok: boolean
  hugetlbfs_mounted: boolean
  vfio_loaded: boolean
  uio_loaded: boolean
  nm_unmanaged_configured: boolean
}

export interface RoutePreset {
  id: string
  name: string
  description: string
  port0_ip: string
  port0_gw: string
  port1_ip: string
  port1_gw: string
  port0_vlan: number | null
  port1_vlan: number | null
}

export interface DutRouteHint {
  side: string
  dut_ip: string
  route_hint: string
}

export interface PortAllocationItem {
  port1: string
  port2: string
  username: string
  allocated_at: string
}

export interface NicsResponse {
  success: boolean
  current_user: string
  is_admin: boolean
  chassis_name?: string
  rows: NicRow[]
  ports: NicPort[]
  environment: DpdkEnvironment
  allocations: Record<string, { username: string; allocated_at: string; pair: string }>
  allocation_list: PortAllocationItem[]
  user_allocation: PortAllocationItem | null
  cfg_summary: CfgSummary | null
  route_presets: RoutePreset[]
  error?: string
}

export interface StlProfileEntry {
  value: string
  filename: string
  scope: string
  category: string
  summary: string
  use_case: string
  rate_advice: string
  traffic_model: string
  stream_count: number
  protocols: string[]
  risk_note: string
}

export interface AstfProfileEntry {
  value: string
  filename: string
  scope: 'builtin' | 'customize'
  label: string
}

export interface TrexTask {
  id: number
  username: string
  mode: string
  config_file: string
  duration: number
  multiplier: number | string | null
  run_params: Record<string, any>
  start_time: string
  end_time: string
  status: 'running' | 'completed' | 'stopped' | 'failed'
  pid: number
  created_at: string
  error_message?: string | null
  recent_logs?: string[]
  live_stats?: LiveStats | null
}

export interface StatsHistoryPoint {
  time: string
  ts: number
  tx_bps: number
  tx_bps_l1: number
  rx_bps: number
  rx_bps_l1: number
  tx_pps: number
  rx_pps: number
  tx_cps: number
  drop_rate_bps: number
  cpu_util: number
  active_flows: number
  queue_full: number
}

export interface TaskListResponse {
  success: boolean
  is_admin: boolean
  running_tasks: TrexTask[]
  tasks: TrexTask[]
  running_count: number
  history_count: number
  total_count: number
  total_pages: number
  current_page: number
  page_size: number
  error?: string
}

export interface TaskDetailResponse {
  success: boolean
  task: TrexTask
  live_stats: LiveStats | null
  live_stats_error: string | null
  stats_history: StatsHistoryPoint[]
  recent_logs: string[]
  can_stop: boolean
  error?: string
}

export interface LivePortStats {
  port_id: number
  name: string
  link?: string
  status?: string
  tx_bps: number
  tx_bps_l1: number
  rx_bps: number
  rx_bps_l1: number
  tx_pps: number
  rx_pps: number
  opackets: number
  ipackets: number
  obytes: number
  ibytes: number
}

export interface LiveStats {
  tx_bps: number
  tx_bps_l1: number
  rx_bps: number
  rx_bps_l1: number
  tx_pps: number
  rx_pps: number
  tx_cps: number
  cpu_util: number
  rx_cpu_util: number
  queue_full: number
  drop_rate_bps: number
  active_flows: number
  open_flows: number
  socket_util: number
  opackets: number
  ipackets: number
  obytes: number
  ibytes: number
  ports?: LivePortStats[]
  updated_at?: string
}
