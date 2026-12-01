<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { login } from '@/api/user'
import { setAuth } from '@/utils/auth'

const route = useRoute()
const router = useRouter()

const formRef = ref()
const loading = ref(false)
// 支持从注册页带过来的用户名，注册完直接填好
const form = reactive({
  username: (route.query.username || '').toString(),
  password: '',
})

const rules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleSubmit() {
  await formRef.value.validate()
  loading.value = true
  try {
    const data = await login({ username: form.username, password: form.password })
    setAuth(data.access_token, data.user)
    ElMessage.success('登录成功')
    // 按角色跳转：管理员去名单页，教师去审核页，学生去比赛列表页；登录前想去的页面优先
    const homeByRole =
      data.user.role === 'admin'
        ? '/roster'
        : data.user.role === 'teacher'
          ? '/teacher/review'
          : '/student/competitions'
    const target = route.query.redirect
    router.push(typeof target === 'string' && target !== '/' ? target : homeByRole)
  } catch {
    // 错误提示已在 axios 拦截器里弹出
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <!-- 左侧品牌展示区 -->
    <div class="brand-panel">
      <div class="brand-inner">
        <div class="logo-row">
          <span class="logo-chip">
            <el-icon :size="22"><Trophy /></el-icon>
          </span>
          <span class="logo-text">大学生竞赛协作与评审平台</span>
        </div>
        <h1 class="headline">让竞赛申报与评审<br />更高效 · 更公平</h1>
        <p class="slogan">面向全校师生的竞赛全流程协作平台，从团队申报到专家评审，一站式完成。</p>
        <ul class="features">
          <li>
            <span class="feature-icon"><el-icon><Flag /></el-icon></span>
            竞赛信息发布，申报进度全掌握
          </li>
          <li>
            <span class="feature-icon"><el-icon><Files /></el-icon></span>
            团队在线组建，申报材料多版本管理
          </li>
          <li>
            <span class="feature-icon"><el-icon><ChatDotRound /></el-icon></span>
            指导教师审核，意见反馈及时送达
          </li>
          <li>
            <span class="feature-icon"><el-icon><Medal /></el-icon></span>
            评委在线打分，成绩自动汇总排名
          </li>
        </ul>
      </div>
      <div class="brand-footer">© 2026 大学生竞赛协作与评审平台</div>
      <!-- 装饰元素 -->
      <span class="deco deco-1"></span>
      <span class="deco deco-2"></span>
      <span class="deco deco-3"></span>
      <span class="deco deco-ring"></span>
    </div>

    <!-- 右侧登录表单区 -->
    <div class="form-panel">
      <div class="form-box">
        <span class="form-logo">
          <el-icon :size="26"><Trophy /></el-icon>
        </span>
        <h2 class="form-title">欢迎登录</h2>
        <p class="form-sub">大学生竞赛协作与评审平台 · 管理端</p>
        <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent>
          <el-form-item prop="username">
            <el-input
              v-model="form.username"
              placeholder="账号（学号 / 工号）"
              :prefix-icon="User"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="密码"
              :prefix-icon="Lock"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-button
            class="login-btn"
            type="primary"
            size="large"
            :loading="loading"
            @click="handleSubmit"
          >
            登 录
          </el-button>
        </el-form>

        <div class="register-row">
          <el-button link type="primary" @click="router.push({ path: '/forgot-password', query: { username: form.username } })">
            忘记密码？
          </el-button>
          <span class="row-divider">|</span>
          还没有账号？
          <el-button link type="primary" @click="router.push('/register')">使用激活码注册</el-button>
        </div>
        <p class="tips">激活码由系统管理员核实身份后发放，仅限校内人员注册</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  height: 100%;
  overflow: hidden;
}

/* ---------- 左侧品牌区 ---------- */
.brand-panel {
  position: relative;
  flex: 1.2;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 48px 8%;
  background: linear-gradient(140deg, #17255a 0%, #1e40af 48%, #4338ca 100%);
  color: #fff;
  overflow: hidden;
}

.brand-inner {
  position: relative;
  z-index: 1;
}

.logo-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 56px;
}

.logo-chip {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(4px);
}

.logo-text {
  font-size: 17px;
  font-weight: 600;
  letter-spacing: 1px;
}

.headline {
  margin: 0 0 18px;
  font-size: 40px;
  line-height: 1.35;
  font-weight: 700;
  letter-spacing: 2px;
}

.slogan {
  max-width: 480px;
  margin: 0 0 48px;
  font-size: 15px;
  line-height: 1.9;
  color: rgba(255, 255, 255, 0.72);
}

.features {
  display: grid;
  gap: 18px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.features li {
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 15px;
  color: rgba(255, 255, 255, 0.88);
}

.feature-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.12);
}

.brand-footer {
  position: absolute;
  left: 8%;
  bottom: 28px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.45);
}

/* 装饰：大小圆与圆环，缓慢浮动 */
.deco {
  position: absolute;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.07);
  animation: float 9s ease-in-out infinite;
}

.deco-1 {
  width: 340px;
  height: 340px;
  right: -120px;
  top: -120px;
}

.deco-2 {
  width: 180px;
  height: 180px;
  right: 12%;
  bottom: -70px;
  animation-delay: 2s;
}

.deco-3 {
  width: 90px;
  height: 90px;
  left: -30px;
  bottom: 22%;
  animation-delay: 4s;
}

.deco-ring {
  width: 130px;
  height: 130px;
  right: 20%;
  top: 18%;
  background: transparent;
  border: 1.5px solid rgba(255, 255, 255, 0.18);
  animation-delay: 3s;
}

@keyframes float {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-16px);
  }
}

/* ---------- 右侧表单区 ---------- */
.form-panel {
  flex: 1;
  display: grid;
  place-items: center;
  background: #f5f7fb;
  padding: 24px;
}

.form-box {
  width: 400px;
  padding: 44px 40px 36px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(23, 37, 90, 0.08);
}

.form-logo {
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  margin-bottom: 20px;
  border-radius: 14px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 6px 16px rgba(67, 56, 202, 0.35);
}

.form-title {
  margin: 0 0 6px;
  font-size: 24px;
  font-weight: 700;
  color: #1f2937;
}

.form-sub {
  margin: 0 0 28px;
  font-size: 13px;
  color: #9ca3af;
}

.login-btn {
  width: 100%;
  margin-top: 6px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  letter-spacing: 6px;
  transition: opacity 0.2s;
}

.login-btn:hover {
  opacity: 0.9;
}

.register-row {
  margin-top: 14px;
  font-size: 13px;
  color: #606266;
  text-align: center;
}

.row-divider {
  margin: 0 6px;
  color: #dcdfe6;
}

.tips {
  margin: 6px 0 0;
  font-size: 12px;
  color: #b0b7c3;
  text-align: center;
}

/* ---------- 小屏适配：隐藏品牌区，表单占满 ---------- */
@media (max-width: 860px) {
  .brand-panel {
    display: none;
  }

  .form-panel {
    background: linear-gradient(140deg, #17255a 0%, #1e40af 48%, #4338ca 100%);
  }

  .form-box {
    width: min(400px, 92vw);
  }
}
</style>
