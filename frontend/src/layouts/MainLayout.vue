<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Activity,
  Network,
  Layers,
  Terminal,
  BookOpen,
  ShieldAlert,
  ListChecks,
  ClipboardList,
  KeyRound,
  LogOut,
  Menu,
  X,
} from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { apiJson } from '../api/client'
import type { DpdkEnvironment, PortAllocationItem } from '../types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const env = ref<DpdkEnvironment | null>(null)
const userAlloc = ref<PortAllocationItem | null>(null)
const systemOnline = ref(true)
const mobileMenuOpen = ref(false)
const clockText = ref(new Date().toLocaleTimeString('zh-CN', { hour12: false }))
const logoUrl = '/static/trex_logo.png?v=20261218'

let pollTimer: number | undefined
let clockTimer: number | undefined

const primaryNavItems = [
  { path: '/trex', code: 'TRAFFIC', label: 'TRex 打流控制', icon: Activity },
  { path: '/trex/tasks', code: 'TASKS', label: '任务中心', icon: ClipboardList },
  { path: '/network_ports', code: 'PORTS', label: '网口配置', icon: Network },
  { path: '/trex/astf-editor', code: 'ASTF', label: 'ASTF 编排', icon: Layers },
  { path: '/terminal', code: 'SHELL', label: 'Web 终端', icon: Terminal },
  { path: '/trex/docs', code: 'MANUAL', label: '使用文档', icon: BookOpen },
]

const adminNavItems = [
  { path: '/trex/admin', code: 'TASKS', label: '任务管理', icon: ListChecks },
  { path: '/iptables', code: 'FIREWALL', label: '主机防火墙', icon: ShieldAlert },
]

const modeLabel = computed(() => {
  const m = auth.cfgSummary?.net_mode
  if (m === 'l3') return 'L3-自动ARP'
  if (m === 'l3_static') return 'L3-静态MAC'
  if (m === 'l2') return 'L2-透明桥接'
  return '未配置'
})

async function refreshHeaderStatus() {
  try {
    const res = await apiJson<any>('/api/nics')
    if (res.success) {
      env.value = res.environment
      userAlloc.value = res.user_allocation
      systemOnline.value = true
      await auth.fetchMe(true)
    } else {
      systemOnline.value = false
    }
  } catch {
    systemOnline.value = false
  }
}

async function handleLogout() {
  await auth.logout()
  router.push('/login')
}

function goNav(path: string) {
  mobileMenuOpen.value = false
  router.push(path)
}

onMounted(() => {
  refreshHeaderStatus()
  pollTimer = window.setInterval(refreshHeaderStatus, 10000)
  clockTimer = window.setInterval(() => {
    clockText.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  }, 1000)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
  if (clockTimer) clearInterval(clockTimer)
})
</script>

<template>
  <div class="min-h-screen flex px-screen-bg text-[#E6EDF3] relative">
    <!-- 移动端抽屉遮罩 -->
    <div
      v-if="mobileMenuOpen"
      @click="mobileMenuOpen = false"
      class="fixed inset-0 z-40 bg-[#05070A]/80 lg:hidden"
    />

    <!-- 左侧像素 OS 主菜单 Sidebar -->
    <aside
      class="fixed inset-y-0 left-0 z-50 w-64 shrink-0 bg-[#11161F] border-r-2 border-[#303B4C] flex flex-col transition-transform duration-150 lg:translate-x-0"
      :class="mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <!-- 复古 ASCII / 像素 Logo 区 -->
      <div class="px-4 py-4 border-b-2 border-[#232C3A] bg-[#0D1117] flex items-center justify-between gap-2">
        <div class="flex items-center gap-2.5 min-w-0">
          <img :src="logoUrl" alt="TRex Logo" class="w-10 h-10 object-contain shrink-0" />
          <div class="min-w-0">
            <div class="font-arcade text-xs text-[#39FF88] tracking-wider leading-relaxed">
              TREX-OS
            </div>
            <div class="text-[11px] font-mono text-[#29D9FF] mt-1">
              [ 16-BIT 流量发生器控制台 ]
            </div>
          </div>
        </div>
        <button
          type="button"
          @click="mobileMenuOpen = false"
          class="lg:hidden px-1.5 py-1 border border-[#303B4C] text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"
        >
          <X class="w-4 h-4 px-icon" />
        </button>
      </div>

      <!-- 游戏菜单导航 -->
      <nav class="flex-1 px-3 py-4 space-y-1.5 overflow-y-auto">
        <div class="px-2 pb-1 text-[10px] font-mono text-[#8B9BB4] tracking-wider">
          [ 功能导航 ]
        </div>

        <button
          v-for="item in primaryNavItems"
          :key="item.path"
          type="button"
          @click="goNav(item.path)"
          class="w-full text-left flex items-center justify-between gap-2 px-3 py-2.5 border-2 transition-colors cursor-pointer"
          :class="route.path === item.path
            ? 'bg-[#172822] border-[#39FF88] text-[#39FF88] shadow-[3px_3px_0_#05070A]'
            : 'bg-[#161B22] border-transparent text-[#8B9BB4] hover:text-[#E6EDF3] hover:bg-[#1C2330] hover:border-[#303B4C]'"
        >
          <span class="flex items-center gap-2 min-w-0">
            <span class="font-mono text-xs shrink-0" :class="route.path === item.path ? 'text-[#39FF88] px-blink' : 'text-[#4A5B73]'">
              {{ route.path === item.path ? '▶' : '◆' }}
            </span>
            <component :is="item.icon" class="w-4 h-4 shrink-0 px-icon" />
            <span class="text-xs font-medium truncate">{{ item.label }}</span>
          </span>
          <span
            v-if="route.path === item.path"
            class="text-[10px] font-mono px-1.5 py-0.5 bg-[#39FF88] text-[#07130D] font-bold shrink-0"
          >
            当前
          </span>
        </button>

        <template v-if="auth.isAdmin">
          <div class="my-3 border-t-2 border-dashed border-[#232C3A]" />
          <div class="px-2 pb-1 text-[10px] font-mono text-[#FFD166] tracking-wider">
            [ 系统管理 ]
          </div>

          <button
            v-for="item in adminNavItems"
            :key="item.path"
            type="button"
            @click="goNav(item.path)"
            class="w-full text-left flex items-center justify-between gap-2 px-3 py-2.5 border-2 transition-colors cursor-pointer"
            :class="route.path === item.path
              ? 'bg-[#2A2312] border-[#FFD166] text-[#FFD166] shadow-[3px_3px_0_#05070A]'
              : 'bg-[#161B22] border-transparent text-[#8B9BB4] hover:text-[#E6EDF3] hover:bg-[#1C2330] hover:border-[#303B4C]'"
          >
            <span class="flex items-center gap-2 min-w-0">
              <span class="font-mono text-xs shrink-0" :class="route.path === item.path ? 'text-[#FFD166] px-blink' : 'text-[#4A5B73]'">
                {{ route.path === item.path ? '▶' : '⚙' }}
              </span>
              <component :is="item.icon" class="w-4 h-4 shrink-0 px-icon" />
              <span class="text-xs font-medium truncate">{{ item.label }}</span>
            </span>
            <span
              v-if="route.path === item.path"
              class="text-[10px] font-mono px-1.5 py-0.5 bg-[#FFD166] text-[#1A1304] font-bold shrink-0"
            >
              当前
            </span>
          </button>
        </template>
      </nav>

      <!-- 底部玩家/操作员档案卡 -->
      <div class="p-3 border-t-2 border-[#232C3A] bg-[#0D1117] space-y-2.5">
        <div class="px-inset p-2.5 text-xs">
          <div class="flex items-center justify-between text-[11px] font-mono text-[#8B9BB4]">
            <span>当前操作员</span>
            <span v-if="auth.isAdmin" class="px-tag px-tag-yellow">管理员</span>
            <span v-else class="px-tag px-tag-cyan">操作员</span>
          </div>
          <div class="mt-1.5 font-mono text-sm text-[#39FF88] font-bold truncate">
            &gt; {{ auth.username }}_
          </div>
        </div>

        <div class="grid grid-cols-2 gap-2">
          <router-link
            to="/change_password"
            @click="mobileMenuOpen = false"
            class="px-btn py-1.5 text-[11px]"
          >
            <KeyRound class="w-3.5 h-3.5 px-icon" />
            改密
          </router-link>
          <button
            type="button"
            @click="handleLogout"
            class="px-btn px-btn-red py-1.5 text-[11px]"
          >
            <LogOut class="w-3.5 h-3.5 px-icon" />
            退出
          </button>
        </div>
      </div>
    </aside>

    <!-- 主内容区 -->
    <div class="flex-1 flex flex-col min-w-0 lg:pl-64">
      <!-- 顶部像素 HUD 状态栏 -->
      <header class="shrink-0 px-4 lg:px-6 py-2.5 border-b-2 border-[#303B4C] bg-[#11161F] flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <button
            type="button"
            @click="mobileMenuOpen = true"
            class="lg:hidden px-btn px-2.5 py-1.5 text-xs"
          >
            <Menu class="w-4 h-4 px-icon" />
            菜单
          </button>

          <div class="flex items-center gap-2">
            <span class="px-led" :class="systemOnline ? 'px-led-green px-blink' : 'px-led-red'" />
            <span class="font-mono text-xs font-bold" :class="systemOnline ? 'text-[#39FF88]' : 'text-[#FF4D6D]'">
              {{ systemOnline ? '系统在线' : '连接断开' }}
            </span>
          </div>

          <span class="hidden sm:inline text-[#303B4C]">|</span>
          <span class="text-xs font-mono text-[#29D9FF] truncate">
            // {{ route.meta.title || 'TRex Web 控制台' }}
          </span>
        </div>

        <!-- 右侧 HUD 遥测徽标 -->
        <div class="flex flex-wrap items-center gap-2 text-[11px] font-mono">
          <span class="hidden xl:inline-flex px-tag px-tag-cyan">
            版本 3.06
          </span>

          <span
            v-if="env"
            class="hidden md:inline-flex px-tag"
            :class="env.hugepages_ok ? 'px-tag-green' : 'px-tag-yellow'"
          >
            大页内存 {{ env.hugepages_free }}/{{ env.hugepages_total }}
          </span>

          <router-link
            to="/network_ports"
            class="px-tag px-data-font hover:opacity-90 transition"
            :class="userAlloc && auth.cfgExists ? 'px-tag-green' : 'px-tag-yellow'"
          >
            <span class="px-led" :class="userAlloc && auth.cfgExists ? 'px-led-green' : 'px-led-yellow'" />
            <span v-if="userAlloc && auth.cfgExists">
              {{ userAlloc.port1 }} ↔ {{ userAlloc.port2 }} [{{ modeLabel }}]
            </span>
            <span v-else>[ 未绑定网口 · 点击配置 ]</span>
          </router-link>

          <span class="hidden sm:inline-flex px-tag text-[#E6EDF3] border-[#303B4C]">
            {{ clockText }}
          </span>
        </div>
      </header>

      <!-- 页面内容槽 -->
      <main class="flex-1 p-4 sm:p-6 overflow-y-auto overflow-x-hidden">
        <router-view />
      </main>
    </div>
  </div>
</template>
