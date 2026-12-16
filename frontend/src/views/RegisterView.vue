<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Lock, User, UserPlus } from 'lucide-vue-next'
import { apiJson } from '../api/client'

const router = useRouter()
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref('')
const success = ref('')

async function handleSubmit() {
  error.value = ''
  success.value = ''
  if (!username.value.trim()) {
    error.value = '用户名不能为空'
    return
  }
  if (password.value.length < 6) {
    error.value = '密码长度至少 6 位'
    return
  }
  if (password.value !== confirmPassword.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    const res = await apiJson<{ success: boolean; message?: string; error?: string }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        username: username.value.trim(),
        password: password.value,
        confirm_password: confirmPassword.value,
      }),
    })
    if (res.success) {
      success.value = '注册成功，正在跳转登录...'
      setTimeout(() => router.push('/login'), 1000)
    } else {
      error.value = res.error || '注册失败'
    }
  } catch (err: any) {
    error.value = err.message || '网络请求失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen relative flex items-center justify-center px-screen-bg px-4 py-8">
    <div class="w-full max-w-md px-card-accent">
      <div class="px-card-head border-b-2 border-[#303B4C]">
        <div class="flex items-center gap-2">
          <span class="px-led px-led-cyan px-blink" />
          <span class="font-mono text-xs font-bold text-[#29D9FF]">[ 账号注册 // TREX-OS ]</span>
        </div>
        <span class="px-tag px-tag-cyan">新用户</span>
      </div>

      <div class="p-6 sm:p-7 space-y-5">
        <div class="px-inset p-3.5 flex items-center gap-3">
          <div class="w-10 h-10 bg-[#103244] border-2 border-[#29D9FF] flex items-center justify-center text-[#29D9FF] shrink-0">
            <UserPlus class="w-5 h-5 px-icon" />
          </div>
          <div>
            <h1 class="font-mono text-base font-bold text-[#E6EDF3]">注册操作员账号</h1>
            <p class="text-[11px] font-mono text-[#8B9BB4]">自动初始化独立 TRex 工作目录</p>
          </div>
        </div>

        <div v-if="error" class="px-3 py-2.5 bg-[#3D1420] border-2 border-[#FF4D6D] text-[#FF4D6D] text-xs font-mono">
          [错误] {{ error }}
        </div>
        <div v-if="success" class="px-3 py-2.5 bg-[#163B28] border-2 border-[#39FF88] text-[#39FF88] text-xs font-mono">
          [成功] {{ success }}
        </div>

        <form @submit.prevent="handleSubmit" class="space-y-4">
          <div>
            <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 用户名（英文字母或数字）</label>
            <div class="relative">
              <User class="w-4 h-4 text-[#8B9BB4] absolute left-3 top-1/2 -translate-y-1/2 px-icon" />
              <input v-model="username" type="text" placeholder="请输入用户名_" class="px-input w-full pl-9 pr-3 py-2.5 text-sm" />
            </div>
          </div>

          <div>
            <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 设置密码（至少 6 位）</label>
            <div class="relative">
              <Lock class="w-4 h-4 text-[#8B9BB4] absolute left-3 top-1/2 -translate-y-1/2 px-icon" />
              <input v-model="password" type="password" placeholder="请输入密码_" class="px-input w-full pl-9 pr-3 py-2.5 text-sm" />
            </div>
          </div>

          <div>
            <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 确认密码</label>
            <div class="relative">
              <Lock class="w-4 h-4 text-[#8B9BB4] absolute left-3 top-1/2 -translate-y-1/2 px-icon" />
              <input v-model="confirmPassword" type="password" placeholder="请再次输入密码_" class="px-input w-full pl-9 pr-3 py-2.5 text-sm" />
            </div>
          </div>

          <button type="submit" :disabled="loading" class="px-btn px-btn-cyan-solid w-full py-2.5 text-sm">
            {{ loading ? '[ 正在创建账号... ]' : '[ 注册账号 ]' }}
          </button>
        </form>

        <div class="pt-3 border-t-2 border-dashed border-[#232C3A] text-center text-xs font-mono text-[#8B9BB4]">
          已有账号？
          <router-link to="/login" class="text-[#39FF88] hover:underline font-bold ml-1">[ 返回登录 ]</router-link>
        </div>
      </div>
    </div>
  </div>
</template>
