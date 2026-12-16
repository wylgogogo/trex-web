<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Download, Plus, Power, RefreshCw, Trash2, Upload } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useToast } from '../composables/useToast'

const { toast } = useToast()

interface RuleItem {
  id: number
  chain: string
  target: string
  protocol: string
  source: string
  destination: string
  port: string
  description: string
  is_active: number | boolean
}

const rules = ref<RuleItem[]>([])
const restoreInputRef = ref<HTMLInputElement | null>(null)

const form = reactive({
  chain: 'INPUT',
  target: 'ACCEPT',
  protocol: 'tcp',
  source: 'any',
  destination: 'any',
  port: '',
  description: '',
})

async function loadRules() {
  const res = await apiJson<{ success: boolean; rules: RuleItem[] }>('/iptables/rules')
  if (res.success) rules.value = res.rules || []
}

async function addRule() {
  const res = await apiJson<any>('/iptables/add', {
    method: 'POST',
    body: JSON.stringify(form),
  })
  if (res.success) {
    toast.success(res.message || '规则添加成功')
    form.port = ''
    form.description = ''
    await loadRules()
  } else {
    toast.error(res.error || '添加失败')
  }
}

async function toggleRule(rule: RuleItem) {
  const res = await apiJson<any>('/iptables/toggle', {
    method: 'POST',
    body: JSON.stringify({ rule_id: rule.id, enable: !rule.is_active }),
  })
  if (res.success) {
    toast.success(res.message)
    await loadRules()
  } else {
    toast.error(res.error || '操作失败')
  }
}

async function deleteRule(ruleId: number) {
  const res = await apiJson<any>('/iptables/delete', {
    method: 'POST',
    body: JSON.stringify({ rule_id: ruleId }),
  })
  if (res.success) {
    toast.success(res.message)
    await loadRules()
  } else {
    toast.error(res.error || '删除失败')
  }
}

async function applyTemplate(template: string) {
  const res = await apiJson<any>('/iptables/template', {
    method: 'POST',
    body: JSON.stringify({ template }),
  })
  if (res.success) {
    toast.success(res.message)
    await loadRules()
  } else {
    toast.error(res.error || '模板应用失败')
  }
}

async function handleRestore(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const fd = new FormData()
  fd.append('backup_file', file)
  const res = await apiJson<any>('/iptables/restore', { method: 'POST', body: fd })
  if (res.success) {
    toast.success(res.message)
    await loadRules()
  } else {
    toast.error(res.error || '恢复失败')
  }
  input.value = ''
}

onMounted(loadRules)
</script>

<template>
  <div class="space-y-6">
    <div class="px-card p-4 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="px-section-title mr-1">[ 常用规则模板 ]</span>
        <button
          v-for="tpl in [
            { id: 'ssh_allow', label: '放行 SSH' },
            { id: 'web_allow', label: '放行 Web' },
            { id: 'ping_allow', label: '放行 Ping' },
          ]"
          :key="tpl.id"
          @click="applyTemplate(tpl.id)"
          class="px-btn px-2.5 py-1 text-[11px]"
        >
          [ {{ tpl.label }} ]
        </button>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <a href="/iptables/backup" class="px-btn px-btn-cyan px-3 py-1.5 text-xs">
          <Download class="w-3.5 h-3.5 px-icon" /> [ 导出备份 ]
        </a>
        <input ref="restoreInputRef" type="file" accept=".json" class="hidden" @change="handleRestore" />
        <button @click="restoreInputRef?.click()" class="px-btn px-btn-yellow px-3 py-1.5 text-xs">
          <Upload class="w-3.5 h-3.5 px-icon" /> [ 导入恢复 ]
        </button>
        <button @click="loadRules" class="px-btn px-3 py-1.5 text-xs">
          <RefreshCw class="w-3.5 h-3.5 px-icon" /> [ 刷新 ]
        </button>
      </div>
    </div>

    <div class="px-card">
      <div class="px-card-head">
        <span class="px-section-title">[ 新增防火墙规则 ]</span>
      </div>
      <div class="p-4 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-xs items-end">
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">规则链</label>
          <select v-model="form.chain" class="px-select w-full px-2.5 py-2">
            <option value="INPUT">INPUT</option>
            <option value="OUTPUT">OUTPUT</option>
            <option value="FORWARD">FORWARD</option>
          </select>
        </div>
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">动作</label>
          <select v-model="form.target" class="px-select w-full px-2.5 py-2">
            <option value="ACCEPT">放行 (ACCEPT)</option>
            <option value="DROP">丢弃 (DROP)</option>
            <option value="REJECT">拒绝 (REJECT)</option>
          </select>
        </div>
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">协议</label>
          <select v-model="form.protocol" class="px-select w-full px-2.5 py-2">
            <option value="tcp">tcp</option>
            <option value="udp">udp</option>
            <option value="icmp">icmp</option>
          </select>
        </div>
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">源 IP</label>
          <input v-model="form.source" class="px-input w-full px-2.5 py-2" />
        </div>
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">端口</label>
          <input v-model="form.port" placeholder="80 或 80:90_" class="px-input w-full px-2.5 py-2" />
        </div>
        <div>
          <label class="block text-[#8B9BB4] font-mono mb-1">备注</label>
          <input v-model="form.description" class="px-input w-full px-2.5 py-2" />
        </div>
        <button @click="addRule" class="px-btn px-btn-green-solid py-2 px-3">
          <Plus class="w-3.5 h-3.5 px-icon" /> [ 添加规则 ]
        </button>
      </div>
    </div>

    <div class="px-card overflow-x-auto">
      <table class="px-table">
        <thead>
          <tr>
            <th>规则链</th>
            <th>动作</th>
            <th>协议</th>
            <th>源地址 → 目的地址</th>
            <th>端口</th>
            <th>备注</th>
            <th>状态</th>
            <th class="text-right!">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rules" :key="r.id">
            <td class="font-bold">{{ r.chain }}</td>
            <td :class="r.target === 'ACCEPT' ? 'text-[#39FF88]' : 'text-[#FF4D6D]'">{{ r.target }}</td>
            <td>{{ r.protocol || 'all' }}</td>
            <td>{{ r.source || 'any' }} → {{ r.destination || 'any' }}</td>
            <td class="text-[#29D9FF]">{{ r.port || '-' }}</td>
            <td class="text-[#8B9BB4]">{{ r.description || '-' }}</td>
            <td>
              <span class="px-tag" :class="r.is_active ? 'px-tag-green' : ''">
                <span class="px-led" :class="r.is_active ? 'px-led-green' : 'px-led-off'" />
                {{ r.is_active ? '启用' : '停用' }}
              </span>
            </td>
            <td class="text-right space-x-2">
              <button @click="toggleRule(r)" class="px-btn px-2 py-1" title="启停">
                <Power class="w-3.5 h-3.5 px-icon" />
              </button>
              <button @click="deleteRule(r.id)" class="px-btn px-btn-red px-2 py-1" title="删除">
                <Trash2 class="w-3.5 h-3.5 px-icon" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
