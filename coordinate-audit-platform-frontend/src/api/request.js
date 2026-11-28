import axios from 'axios'
import { ElMessage } from 'element-plus'
import { clearAuth, getToken } from '@/utils/auth'

const request = axios.create({
  baseURL: '/api',
  timeout: 10000,
})

// 请求拦截器：自动带上 JWT
request.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器：直接返回后端数据；错误统一弹提示；401 踢回登录页
request.interceptors.response.use(
  (resp) => resp.data,
  (error) => {
    const status = error.response?.status
    let detail = error.response?.data?.detail
    // 422 校验错误时 detail 是 [{msg, loc, ...}] 数组，拼成一句中文提示
    if (Array.isArray(detail)) {
      detail = detail.map((d) => (d.msg || '').replace(/^Value error, /, '')).join('；')
    }
    if (status === 401) {
      clearAuth()
      // 登录页本身的 401（密码错误）不跳转，只提示，避免页面刷新丢提示
      if (!window.location.pathname.startsWith('/login')) {
        window.location.href = '/login'
        return Promise.reject(error)
      }
    }
    ElMessage.error(detail || '请求失败，请稍后重试')
    return Promise.reject(error)
  },
)

export default request
