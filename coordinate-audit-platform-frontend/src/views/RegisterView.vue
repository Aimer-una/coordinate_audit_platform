<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { register } from '@/api/user'

const router = useRouter()

const formRef = ref()
const loading = ref(false)
const form = reactive({
  user_no: '',
  real_name: '',
  activate_code: '',
  password: '',
  confirm_password: '',
  phone: '',
  grade_year: '',
  class_name: '',
  email: '',
})

const rules = {
  user_no: [{ required: true, message: '请输入学号/工号', trigger: 'blur' }],
  real_name: [{ required: true, message: '请输入真实姓名', trigger: 'blur' }],
  activate_code: [{ required: true, message: '请输入管理员发放的激活码', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码至少 6 位', trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (rule, value, callback) => {
        if (value !== form.password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
  phone: [{ pattern: /^1\d{10}$/, message: '手机号格式不正确（11 位数字）', trigger: 'blur' }],
  email: [
    { required: true, message: '请输入邮箱（忘记密码时接收验证码用）', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
}

async function handleSubmit() {
  await formRef.value.validate()
  loading.value = true
  try {
    await register({
      user_no: form.user_no,
      real_name: form.real_name,
      activate_code: form.activate_code,
      password: form.password,
      phone: form.phone || null,
      grade_year: form.grade_year || null,
      class_name: form.class_name || null,
      email: form.email || null,
    })
    ElMessage.success('注册成功，请登录')
    // 注册成功后去登录页，并把学号/工号带上方便直接登录
    router.push({ path: '/login', query: { username: form.user_no } })
  } catch {
    // 错误提示已在 axios 拦截器里弹出
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="register-page">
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
      <h2 class="form-title">注册新账号</h2>
      <p class="form-sub">仅限校内人员：请使用管理员发放的激活码注册</p>
      <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent>
        <el-form-item prop="user_no">
          <el-input v-model="form.user_no" placeholder="学号 / 工号" :prefix-icon="User" />
        </el-form-item>
        <el-form-item prop="real_name">
          <el-input v-model="form.real_name" placeholder="真实姓名（需与名单登记一致）" />
        </el-form-item>
        <div class="row">
          <el-form-item prop="grade_year" class="half">
            <el-input v-model="form.grade_year" placeholder="届，如 2026（选填）" />
          </el-form-item>
          <el-form-item prop="class_name" class="half">
            <el-input v-model="form.class_name" placeholder="班级（选填）" />
          </el-form-item>
        </div>
        <p class="optional-tip">届 / 班级仅学生需要填写，教师可留空</p>
        <el-form-item prop="activate_code">
          <el-input
            v-model="form.activate_code"
            placeholder="激活码（向系统管理员领取）"
            :prefix-icon="Lock"
          />
        </el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="密码（至少 6 位）" />
        </el-form-item>
        <el-form-item prop="confirm_password">
          <el-input v-model="form.confirm_password" type="password" show-password placeholder="确认密码" />
        </el-form-item>
        <div class="row">
          <el-form-item prop="phone" class="half">
            <el-input v-model="form.phone" placeholder="手机号（选填）" />
          </el-form-item>
          <el-form-item prop="email" class="half">
            <el-input v-model="form.email" placeholder="邮箱（必填，找回密码用）" />
          </el-form-item>
        </div>
        <el-button
          class="submit-btn"
          type="primary"
          size="large"
          :loading="loading"
          @click="handleSubmit"
        >
          注 册
        </el-button>
      </el-form>
      <p class="tips">
        学号/工号与姓名需已在管理员录入的校内名单中，角色由名单自动决定
        <br />
        已有账号？
        <el-button link type="primary" @click="router.push('/login')">去登录</el-button>
      </p>
    </el-card>

    <div class="page-footer">© 2026 大学生竞赛协作与评审平台</div>
  </div>
</template>

<style scoped>
.register-page {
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

.row {
  display: flex;
  gap: 12px;
}

.half {
  flex: 1;
}

.optional-tip {
  margin: 0 0 14px;
  font-size: 12px;
  color: #9ca3af;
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
