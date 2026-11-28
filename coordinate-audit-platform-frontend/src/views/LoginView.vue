<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { login } from '@/api/user'
import { setAuth } from '@/utils/auth'

const route = useRoute()
const router = useRouter()

const formRef = ref()
const loading = ref(false)
const form = reactive({
  username: '',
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
    // 登录前想去的页面优先；非管理员账号暂时没有可访问页面，提示后留在登录页
    if (data.user.role !== 'admin') {
      ElMessage.warning('当前账号暂无可访问的页面')
      return
    }
    router.push(route.query.redirect || '/roster')
  } catch {
    // 错误提示已在 axios 拦截器里弹出
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <el-card class="login-card">
      <template #header>
        <div class="card-title">大学生竞赛协作与评审平台</div>
      </template>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" size="large">
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" placeholder="学号 / 工号" @keyup.enter="handleSubmit" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="密码"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" class="submit-btn" :loading="loading" @click="handleSubmit">
            登录
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.login-card {
  width: 380px;
}

.card-title {
  text-align: center;
  font-size: 18px;
  font-weight: 600;
}

.submit-btn {
  width: 100%;
}
</style>
