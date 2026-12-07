import { ref } from 'vue'
import { getToken } from '@/utils/auth'
import { getUnreadCount } from '@/api/message'

// 未读消息数：学生端和教师端的布局共用，导航栏上的小红点读它
export const unreadCount = ref(0)

// 拉一次未读数；失败时不改旧值（错误提示由拦截器弹出）
export async function refreshUnread() {
  if (!getToken()) return
  try {
    unreadCount.value = (await getUnreadCount()).unread_count
  } catch {
    // 保持旧值，下一轮轮询再试
  }
}

// 导航栏每 30 秒轮询一次，不需要 WebSocket
export const UNREAD_POLL_MS = 30000
