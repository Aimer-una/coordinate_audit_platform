<script setup>
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { SwitchButton } from '@element-plus/icons-vue'
import { clearAuth, getUser } from '@/utils/auth'
import { UNREAD_POLL_MS, refreshUnread, unreadCount } from '@/utils/messageBadge'

const router = useRouter()
const user = computed(() => getUser())

// 未读消息角标：进入时拉一次，之后定时轮询
let unreadTimer = null
onMounted(() => {
  refreshUnread()
  unreadTimer = setInterval(refreshUnread, UNREAD_POLL_MS)
})
onBeforeUnmount(() => {
  clearInterval(unreadTimer)
  unreadCount.value = 0
})

function handleLogout() {
  clearAuth()
  router.push('/login')
}
</script>

<template>
  <el-container class="layout">
    <el-header class="header">
      <div class="left">
        <div class="brand">
          <span class="logo-chip">
            <el-icon :size="20"><Trophy /></el-icon>
          </span>
          <div class="brand-text">
            <div class="title">大学生竞赛协作与评审平台</div>
            <div class="subtitle">学生端</div>
          </div>
        </div>
        <nav class="nav">
          <router-link to="/student/competitions" class="nav-item" active-class="nav-item--active">
            比赛列表
          </router-link>
          <router-link to="/student/rankings" class="nav-item" active-class="nav-item--active">
            比赛排名
          </router-link>
          <router-link to="/student/my-teams" class="nav-item" active-class="nav-item--active">
            我的队伍
          </router-link>
          <router-link to="/student/messages" class="nav-item" active-class="nav-item--active">
            <el-badge :value="unreadCount" :max="99" :hidden="unreadCount === 0">消息</el-badge>
          </router-link>
          <router-link to="/student/team/create" class="nav-item" active-class="nav-item--active">
            创建队伍
          </router-link>
        </nav>
      </div>
      <div class="right">
        <el-avatar class="avatar" :size="34">
          <el-icon :size="18"><User /></el-icon>
        </el-avatar>
        <div class="user-info">
          <div class="name">{{ user?.real_name }}</div>
          <div class="account">{{ user?.username }}</div>
        </div>
        <el-divider direction="vertical" />
        <el-button class="logout-btn" link @click="handleLogout">
          <el-icon class="logout-icon"><SwitchButton /></el-icon>
          退出登录
        </el-button>
      </div>
    </el-header>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<style scoped>
.layout {
  height: 100%;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  background-color: #fff;
  box-shadow: 0 2px 12px rgba(23, 37, 90, 0.06);
  position: relative;
  z-index: 10;
}

.left {
  display: flex;
  align-items: center;
  gap: 28px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.logo-chip {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 4px 10px rgba(67, 56, 202, 0.3);
}

.brand-text .title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
  letter-spacing: 0.5px;
}

.brand-text .subtitle {
  font-size: 11px;
  color: #9ca3af;
  letter-spacing: 2px;
}

.nav {
  display: flex;
  align-items: center;
  gap: 4px;
}

.nav-item {
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 14px;
  color: #4b5563;
  text-decoration: none;
  transition: all 0.2s;
}

.nav-item :deep(.el-badge) {
  font-size: 14px;
}

.nav-item--active :deep(.el-badge__content) {
  border: none;
}

.nav-item:hover {
  background-color: #f3f4f6;
}

.nav-item--active {
  color: #1d4ed8;
  background-color: rgba(29, 78, 216, 0.08);
  font-weight: 600;
}

.right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.avatar {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  flex-shrink: 0;
}

.user-info {
  line-height: 1.3;
}

.user-info .name {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.user-info .account {
  font-size: 12px;
  color: #9ca3af;
}

.logout-btn {
  color: #6b7280;
}

.logout-icon {
  margin-right: 4px;
}

.logout-btn:hover {
  color: #ef4444;
}

.main {
  background-color: #f5f7fb;
  padding: 20px;
}
</style>
