<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Eye, EyeOff, Lock, Terminal, User } from 'lucide-vue-next'
import { apiJson } from '../api/client'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const username = ref('')
const password = ref('')
const showPwd = ref(false)
const loading = ref(false)
const error = ref('')
const bgVideo = ref('')
const videoRef = ref<HTMLVideoElement | null>(null)

function ensureVideoPlay() {
  const el = videoRef.value
  if (!el) return
  el.muted = true
  el.play().catch(() => {})
}

onMounted(async () => {
  try {
    const res = await apiJson<{ success: boolean; video: string }>('/api/auth/videos')
    if (res.success && res.video) {
      bgVideo.value = res.video.includes('?') ? res.video : `${res.video}?v=h264`
    }
  } catch {
    // ignore
  }
})

async function handleSubmit() {
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  try {
    const res = await apiJson<{ success: boolean; error?: string }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: username.value.trim(), password: password.value }),
    })
    if (res.success) {
      await auth.fetchMe(true)
      const redirect = (route.query.redirect as string) || '/trex'
      router.push(redirect)
    } else {
      error.value = res.error || '登录失败'
    }
  } catch (err: any) {
    error.value = err.message || '网络请求失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen relative flex items-center justify-center px-screen-bg overflow-hidden px-4 py-8">
    <video
      v-if="bgVideo"
      ref="videoRef"
      :src="bgVideo"
      autoplay
      loop
      :muted="true"
      playsinline
      preload="auto"
      @loadeddata="ensureVideoPlay"
      @canplay="ensureVideoPlay"
      class="absolute inset-0 w-full h-full object-cover opacity-35 pointer-events-none"
    />
    <div class="absolute inset-0 px-scanline-overlay pointer-events-none" />

    <div class="relative z-10 w-full max-w-md px-card-accent">
      <!-- 复古窗口标题栏 -->
      <div class="px-card-head border-b-2 border-[#303B4C]">
        <div class="flex items-center gap-2">
          <span class="px-led px-led-green px-blink" />
          <span class="font-mono text-xs font-bold text-[#39FF88]">[ 系统登录 // TREX-OS ]</span>
        </div>
      </div>

      <div class="p-6 sm:p-7 space-y-5">
        <div class="px-inset p-3.5 flex items-center gap-3">
          <div class="w-10 h-10 bg-[#163B28] border-2 border-[#39FF88] flex items-center justify-center text-[#39FF88] shrink-0">
            <Terminal class="w-5 h-5 px-icon" />
          </div>
          <div>
            <h1 class="font-mono text-base font-bold text-[#E6EDF3]">TRex Web 控制台</h1>
            <p class="text-[11px] font-mono text-[#29D9FF]">高速网络流量发生器 v3.06</p>
          </div>
        </div>

        <div v-if="error" class="px-3 py-2.5 bg-[#3D1420] border-2 border-[#FF4D6D] text-[#FF4D6D] text-xs font-mono">
          [错误] {{ error }}
        </div>

        <form @submit.prevent="handleSubmit" class="space-y-4">
          <div>
            <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 用户名</label>
            <div class="relative">
              <User class="w-4 h-4 text-[#8B9BB4] absolute left-3 top-1/2 -translate-y-1/2 px-icon" />
              <input
                v-model="username"
                type="text"
                autocomplete="username"
                placeholder="请输入用户名_"
                class="px-input w-full pl-9 pr-3 py-2.5 text-sm"
              />
            </div>
          </div>

          <div>
            <label class="block text-xs font-mono text-[#8B9BB4] mb-1.5">&gt; 登录密码</label>
            <div class="relative">
              <Lock class="w-4 h-4 text-[#8B9BB4] absolute left-3 top-1/2 -translate-y-1/2 px-icon" />
              <input
                v-model="password"
                :type="showPwd ? 'text' : 'password'"
                autocomplete="current-password"
                placeholder="请输入密码_"
                class="px-input w-full pl-9 pr-10 py-2.5 text-sm"
              />
              <button
                type="button"
                @click="showPwd = !showPwd"
                class="absolute right-3 top-1/2 -translate-y-1/2 text-[#8B9BB4] hover:text-[#29D9FF] cursor-pointer"
              >
                <EyeOff v-if="showPwd" class="w-4 h-4 px-icon" />
                <Eye v-else class="w-4 h-4 px-icon" />
              </button>
            </div>
          </div>

          <button
            type="submit"
            :disabled="loading"
            class="px-btn px-btn-green-solid w-full py-2.5 text-sm"
          >
            {{ loading ? '[ 正在验证登录... ]' : '[ 登录系统 ]' }}
          </button>
        </form>

        <div class="pt-3 border-t-2 border-dashed border-[#232C3A] text-center text-xs font-mono text-[#8B9BB4]">
          还没有账号？
          <router-link to="/register" class="text-[#29D9FF] hover:underline font-bold ml-1">[ 立即注册 ]</router-link>
        </div>
      </div>
    </div>
  </div>
</template>
