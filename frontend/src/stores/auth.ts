import { defineStore } from 'pinia'
import { apiJson } from '../api/client'
import type { CfgSummary, UserSession } from '../types'

interface AuthState {
  initialized: boolean
  authenticated: boolean
  username: string
  isAdmin: boolean
  cfgExists: boolean
  cfgSummary: CfgSummary | null
}

export const useAuthStore = defineStore('auth', {
  state: (): AuthState => ({
    initialized: false,
    authenticated: false,
    username: '',
    isAdmin: false,
    cfgExists: false,
    cfgSummary: null,
  }),
  actions: {
    async fetchMe(force = false) {
      if (this.initialized && !force) return this.authenticated
      try {
        const res = await apiJson<UserSession & { success: boolean }>('/api/auth/me')
        if (res.success && res.authenticated) {
          this.authenticated = true
          this.username = res.username
          this.isAdmin = res.is_admin
          this.cfgExists = res.cfg_exists
          this.cfgSummary = res.cfg_summary
        } else {
          this.resetState()
        }
      } catch {
        this.resetState()
      } finally {
        this.initialized = true
      }
      return this.authenticated
    },
    resetState() {
      this.authenticated = false
      this.username = ''
      this.isAdmin = false
      this.cfgExists = false
      this.cfgSummary = null
    },
    async logout() {
      try {
        await apiJson('/api/auth/logout', { method: 'POST' })
      } finally {
        this.resetState()
        this.initialized = true
      }
    },
  },
})
