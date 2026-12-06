import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getUser, getToken } from '@/utils/auth'
import AdminLayout from '@/layouts/AdminLayout.vue'
import StudentLayout from '@/layouts/StudentLayout.vue'
import TeacherLayout from '@/layouts/TeacherLayout.vue'

// 按角色返回各自的首页兜底路径（未登录则回 /login）
function homePath() {
  const user = getUser()
  if (!user) return '/login'
  if (user.role === 'teacher') return '/teacher/review'
  if (user.role === 'student') return '/student/competitions'
  return '/roster'
}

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
        { path: '', redirect: () => homePath() },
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
        {
          path: 'competitions/create',
          name: 'adminCompetitionCreate',
          component: () => import('@/views/CompetitionCreateView.vue'),
          meta: { title: '创建比赛', requiresAuth: true, roles: ['admin'] },
        },
        {
          path: 'competitions/:compId/ranking',
          name: 'adminRanking',
          component: () => import('@/views/RankingDetailView.vue'),
          meta: { title: '比赛排名', requiresAuth: true, roles: ['admin'] },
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
          path: 'messages',
          name: 'studentMessages',
          component: () => import('@/views/MessageCenterView.vue'),
          meta: { title: '我的消息', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'teams/:teamId',
          name: 'teamDetail',
          component: () => import('@/views/TeamDetailView.vue'),
          meta: { title: '队伍详情', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'team/create',
          name: 'teamCreate',
          component: () => import('@/views/TeamCreateView.vue'),
          meta: { title: '创建队伍', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'rankings',
          name: 'studentRankings',
          component: () => import('@/views/RankingListView.vue'),
          meta: { title: '比赛排名', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'rankings/:compId',
          name: 'studentRanking',
          component: () => import('@/views/RankingDetailView.vue'),
          meta: { title: '比赛排名', requiresAuth: true, roles: ['student'] },
        },
        {
          path: 'competitions/:compId/application',
          name: 'applicationDetail',
          component: () => import('@/views/ApplicationDetailView.vue'),
          meta: { title: '比赛详情与申报', requiresAuth: true, roles: ['student'] },
        },
      ],
    },
    {
      path: '/teacher',
      component: TeacherLayout,
      children: [
        {
          path: 'review',
          name: 'teacherReviewList',
          component: () => import('@/views/TeacherReviewListView.vue'),
          meta: { title: '申报审核', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'messages',
          name: 'teacherMessages',
          component: () => import('@/views/MessageCenterView.vue'),
          meta: { title: '我的消息', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'judging',
          name: 'teacherJudging',
          component: () => import('@/views/JudgeCompetitionsView.vue'),
          meta: { title: '我的评审', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'rankings',
          name: 'teacherRankings',
          component: () => import('@/views/RankingListView.vue'),
          meta: { title: '比赛排名', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'rankings/:compId',
          name: 'teacherRanking',
          component: () => import('@/views/RankingDetailView.vue'),
          meta: { title: '比赛排名', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'judging/:compId',
          name: 'teacherScore',
          component: () => import('@/views/JudgeScoreView.vue'),
          meta: { title: '评审打分', requiresAuth: true, roles: ['teacher'] },
        },
        {
          path: 'review/:teamId',
          name: 'teacherReviewDetail',
          component: () => import('@/views/TeacherReviewDetailView.vue'),
          meta: { title: '审核详情', requiresAuth: true, roles: ['teacher'] },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: () => homePath() },
  ],
})

router.beforeEach((to) => {
  if (to.meta.requiresAuth && !getToken()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.roles) {
    const user = getUser()
    if (!user || !to.meta.roles.includes(user.role)) {
      ElMessage.error('没有权限访问该页面，已跳转到你的首页')
      return homePath()
    }
  }
})

export default router
