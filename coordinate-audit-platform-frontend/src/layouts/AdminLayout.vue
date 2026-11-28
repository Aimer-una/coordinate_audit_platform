<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { clearAuth, getUser } from '@/utils/auth'

const router = useRouter()
const user = computed(() => getUser())

function handleLogout() {
  clearAuth()
  router.push('/login')
}
</script>

<template>
  <el-container class="layout">
    <el-header class="header">
      <div class="title">大学生竞赛协作与评审平台 · 管理端</div>
      <div class="right">
        <span class="name">{{ user?.real_name }}（{{ user?.username }}）</span>
        <el-button link type="danger" @click="handleLogout">退出登录</el-button>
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
  background-color: #fff;
  border-bottom: 1px solid #e4e7ed;
}

.title {
  font-size: 16px;
  font-weight: 600;
}

.right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.name {
  color: #606266;
}

.main {
  background-color: #f5f7fa;
}
</style>
