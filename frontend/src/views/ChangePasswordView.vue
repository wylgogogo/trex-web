<script setup lang="ts">
import { ref } from 'vue'
import { KeyRound } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useToast } from '../composables/useToast'

const { toast } = useToast()

const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const loading = ref(false)

async function handleSubmit() {
  loading.value = true
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: currentPassword.value,
        new_password: newPassword.value,
        confirm_password: confirmPassword.value,
      }),
    })
    if (res.success) {
      toast.success(res.message || '修改成功')
      currentPassword.value = ''
      newPassword.value = ''
      confirmPassword.value = ''
    } else {
      toast.error(res.error || '修改失败')
    }
  } catch (err: any) {
    toast.error(err.message || '网络请求失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="max-w-lg mx-auto px-card">
    <div class="px-card-head">
      <span class="px-section-title flex items-center gap-2">
        <KeyRound class="w-4 h-4 px-icon" />
        [ 安全设置 // 修改密码 ]
      </span>
      <span class="px-tag px-tag-cyan">至少 6 位</span>
    </div>

    <div class="p-6 space-y-4">
      <form @submit.prevent="handleSubmit" class="space-y-4">
        <div>
          <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 当前密码</label>
          <input v-model="currentPassword" type="password" placeholder="请输入当前密码_" class="px-input w-full px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 新密码</label>
          <input v-model="newPassword" type="password" placeholder="请输入新密码_" class="px-input w-full px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 确认新密码</label>
          <input v-model="confirmPassword" type="password" placeholder="请再次输入新密码_" class="px-input w-full px-3 py-2 text-sm" />
        </div>
        <button type="submit" :disabled="loading" class="px-btn px-btn-green-solid px-5 py-2.5 text-xs">
          {{ loading ? '[ 正在保存... ]' : '[ 确认修改密码 ]' }}
        </button>
      </form>
    </div>
  </div>
</template>
