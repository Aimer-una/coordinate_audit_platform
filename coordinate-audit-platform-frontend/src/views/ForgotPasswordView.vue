<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { resetForgotPassword, sendForgotPasswordCode } from '@/api/user'

const route = useRoute()
const router = useRouter()

const formRef = ref()
const sendLoading = ref(false)
const submitting = ref(false)
const countdown = ref(0)
let countdownTimer = null

// 从登录页带过来的学号，直接填好
const form = reactive({
  username: (route.query.username || '').toString(),
  email: '',
  code: '',
  new_password: '',
  confirm_password: '',
})

const rules = {
  username: [{ required: true, message: '请输入学号/工号', trigger: 'blur' }],
  email: [
    { required: true, message: '请输入注册时登记的邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
  code: [{ required: true, message: '请输入邮箱验证码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, message: '密码至少 6 位', trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (rule, value, callback) => {
        if (value !== form.new_password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
}

function stopCountdown() {
  if (countdownTimer) {
    clearInterval(countdownTimer)
    countdownTimer = null
  }
  countdown.value = 0
}

async function handleSendCode() {
  try {
    // 只校验学号和邮箱两个字段，验证码/密码留到重置时一起验
    await formRef.value.validateField(['username', 'email'])
  } catch {
    return
  }
  sendLoading.value = true
  try {
    const res = await sendForgotPasswordCode({
      username: form.username,
      email: form.email,
    })
    ElMessage.success(res.message)
    // 后端 60 秒限频，前端倒计时只是体验层
    countdown.value = 60
    countdownTimer = setInterval(() => {
      countdown.value -= 1
      if (countdown.value <= 0) stopCountdown()
    }, 1000)
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    sendLoading.value = false
  }
}

async function handleSubmit() {
  await formRef.value.validate()
  submitting.value = true
  try {
    const res = await resetForgotPassword({
      username: form.username,
      code: form.code,
      new_password: form.new_password,
    })
    ElMessage.success(res.message)
    // 重置成功回登录页，学号已填好
    router.push({ path: '/login', query: { username: form.username } })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="forgot-page">
    <!-- 背景装饰层（overflow hidden，不产生滚动条） -->
    <div class="bg-layer">
      <span class="deco deco-1"></span>
      <span class="deco deco-2"></span>
      <span class="deco deco-3"></span>
      <span class="deco deco-ring"></span>
    </div>

    <!-- 品牌标识 -->
    <div class="page-brand">
      <span class="brand-chip">
        <el-icon :size="18"><Trophy /></el-icon>
      </span>
      <span class="brand-name">大学生竞赛协作与评审平台</span>
    </div>

    <el-card class="form-card" shadow="never">
      <span class="form-logo">
        <el-icon :size="26"><Trophy /></el-icon>
      </span>
      <h2 class="form-title">找回密码</h2>
      <p class="form-sub">验证码将发送到注册时登记的邮箱，3 分钟内有效</p>
      <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent>
        <el-form-item prop="username">
          <el-input
            v-model="form.username"
            placeholder="学号 / 工号"
            :prefix-icon="User"
          />
        </el-form-item>
        <el-form-item prop="email">
          <el-input v-model="form.email" placeholder="注册时填写的邮箱" />
        </el-form-item>
        <el-form-item prop="code">
          <div class="code-row">
            <el-input v-model="form.code" placeholder="6 位验证码" :prefix-icon="Lock" />
            <el-button
              class="send-btn"
              :disabled="countdown > 0"
              :loading="sendLoading"
              @click="handleSendCode"
            >
              {{ countdown > 0 ? `${countdown}s 后重发` : '获取验证码' }}
            </el-button>
          </div>
        </el-form-item>
        <el-form-item prop="new_password">
          <el-input v-model="form.new_password" type="password" show-password placeholder="新密码（至少 6 位）" />
        </el-form-item>
        <el-form-item prop="confirm_password">
          <el-input v-model="form.confirm_password" type="password" show-password placeholder="确认新密码" />
        </el-form-item>
        <el-button
          class="submit-btn"
          type="primary"
          size="large"
          :loading="submitting"
          @click="handleSubmit"
        >
          重置密码
        </el-button>
      </el-form>
      <p class="tips">
        若提示已发送但邮箱未收到，请确认账号是否登记过邮箱
        <br />
        已有账号？
        <el-button link type="primary" @click="router.push({ path: '/login', query: { username: form.username } })">
          去登录
        </el-button>
      </p>
    </el-card>

    <div class="page-footer">© 2026 大学生竞赛协作与评审平台</div>
  </div>
</template>

<style scoped>
.forgot-page {
  position: relative;
  display: grid;
  place-items: center;
  height: 100%;
  padding: 24px;
  background: linear-gradient(140deg, #17255a 0%, #1e40af 48%, #4338ca 100%);
}

/* 背景装饰层：overflow hidden 裁掉超出部分，不影响页面滚动 */
.bg-layer {
  position: absolute;
  inset: 0;
  overflow: hidden;
}

.deco {
  position: absolute;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.07);
  animation: float 9s ease-in-out infinite;
}

.deco-1 {
  width: 300px;
  height: 300px;
  left: -110px;
  top: -110px;
}

.deco-2 {
  width: 170px;
  height: 170px;
  right: -60px;
  top: 18%;
}

.deco-3 {
  width: 90px;
  height: 90px;
  left: 13%;
  bottom: 14%;
  animation-delay: 3s;
}

.deco-ring {
  width: 120px;
  height: 120px;
  right: 15%;
  bottom: -46px;
  background: transparent;
  border: 1.5px solid rgba(255, 255, 255, 0.18);
  animation-delay: 4s;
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

.page-brand {
  position: absolute;
  top: 22px;
  left: 28px;
  display: flex;
  align-items: center;
  gap: 10px;
  z-index: 1;
}

.brand-chip {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  color: #fff;
  background: rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(4px);
}

.brand-name {
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 1px;
  color: rgba(255, 255, 255, 0.88);
}

.page-footer {
  position: absolute;
  bottom: 18px;
  width: 100%;
  text-align: center;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
  z-index: 1;
}

/* 卡片压在装饰层之上 */
.form-card {
  position: relative;
  z-index: 1;
  width: 430px;
  padding: 40px 40px 32px;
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
  margin: 0 0 24px;
  font-size: 13px;
  color: #9ca3af;
}

.code-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.send-btn {
  flex-shrink: 0;
  width: 118px;
}

.submit-btn {
  width: 100%;
  margin-top: 6px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  letter-spacing: 6px;
  transition: opacity 0.2s;
}

.submit-btn:hover {
  opacity: 0.9;
}

.tips {
  margin: 18px 0 0;
  font-size: 12px;
  line-height: 2;
  color: #b0b7c3;
  text-align: center;
}
</style>
