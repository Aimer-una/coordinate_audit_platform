import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getUser, getToken } from '@/utils/auth'
import AdminLayout from '@/layouts/AdminLayout.vue'
import StudentLayout from '@/layouts/StudentLayout.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('@/views/RegisterView.vue'),
    },
    {
      path: '/forgot-password',
      name: 'forgotPassword',
      component: () => import('@/views/ForgotPasswordView.vue'),
    },
    {
      path: '/',
      component: AdminLayout,
      children: [
        { path: '', redirect: '/roster' },
        {
          path: 'roster',
          name: 'roster',
          component: () => import('@/views/RosterView.vue'),
          meta: { title: '校内人员名单', requiresAuth: true, roles: ['admin'] },
        },
        {
          path: 'competitions',
          name: 'competitions',
          component: () => import('@/views/CompetitionView.vue'),
          meta: { title: '竞赛管理', requiresAuth: true, roles: ['admin'] },
        },
      ],
    },
    {
      path: '/student',
      component: StudentLayout,
      children: [
        {
          path: 'competitions',
          name: 'studentCompetitions',
          component: () => import('@/views/CompetitionListView.vue'),
          meta: { title: '比赛列表', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'my-teams',
          name: 'myTeams',
          component: () => import('@/views/MyTeamsView.vue'),
          meta: { title: '我的队伍', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'team/create',
          name: 'teamCreate',
          component: () => import('@/views/TeamCreateView.vue'),
          meta: { title: '创建队伍', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'competitions/:compId/application',
          name: 'applicationDetail',
          component: () => import('@/views/ApplicationDetailView.vue'),
          meta: { title: '比赛详情与申报', requiresAuth: true, roles: ['student'] },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/roster' },
  ],
})

router.beforeEach((to) => {
  if (to.meta.requiresAuth && !getToken()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.roles) {
    const user = getUser()
    if (!user || !to.meta.roles.includes(user.role)) {
      ElMessage.error('没有权限访问该页面')
      return false
    }
  }
})

export default router
