import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { guestOnly: true, title: '登录' } },
    { path: '/register', name: 'register', component: () => import('../views/RegisterView.vue'), meta: { guestOnly: true, title: '注册' } },
    {
      path: '/',
      component: () => import('../layouts/MainLayout.vue'),
      meta: { requiresAuth: true },
      children: [
        { path: '', redirect: '/trex' },
        { path: 'trex', name: 'trex', component: () => import('../views/TrexControlView.vue'), meta: { title: 'TRex 打流控制' } },
        { path: 'trex/tasks', name: 'trex_tasks', component: () => import('../views/TasksView.vue'), meta: { title: '任务中心' } },
        { path: 'network_ports', name: 'network_ports', component: () => import('../views/NetworkPortsView.vue'), meta: { title: '网口配置与绑定' } },
        { path: 'trex/astf-editor', name: 'astf_editor', component: () => import('../views/AstfEditorView.vue'), meta: { title: 'ASTF 协议编排' } },
        { path: 'terminal', name: 'terminal', component: () => import('../views/TerminalView.vue'), meta: { title: 'Web 终端' } },
        { path: 'trex/docs', name: 'trex_docs', component: () => import('../views/TrexDocsView.vue'), meta: { title: '使用文档' } },
        { path: 'trex/admin', name: 'trex_admin', component: () => import('../views/TrexAdminView.vue'), meta: { requiresAdmin: true, title: '任务管理' } },
        { path: 'iptables', name: 'iptables', component: () => import('../views/IptablesView.vue'), meta: { requiresAdmin: true, title: '主机防火墙' } },
        { path: 'change_password', name: 'change_password', component: () => import('../views/ChangePasswordView.vue'), meta: { title: '修改密码' } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/trex' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.fetchMe()
  }

  if (to.meta.requiresAuth && !auth.authenticated) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.guestOnly && auth.authenticated) {
    return { path: '/trex' }
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return { path: '/trex' }
  }
  if (to.meta.title) {
    document.title = `${to.meta.title} · TRex Web`
  }
})

export default router
