import request from './request'

/** 我的消息（新的在前）：{ items, unread_count, pending_count } */
/** 我的消息（按页）：params = { page, page_size }；返回 { items, total, unread_count, pending_count } */
export const listMessages = (params) => request.get('/messages', { params })

/** 未读消息数（导航栏红点用） */
export const getUnreadCount = () => request.get('/messages/unread-count')

/** 把我的消息全部标记为已读 */
export const markAllRead = () => request.post('/messages/read')

/** 同意入队邀请 */
export const acceptInvitation = (messageId) => request.post(`/messages/${messageId}/accept`)

/** 拒绝入队邀请，reason 选填 */
export const rejectInvitation = (messageId, reason) =>
  request.post(`/messages/${messageId}/reject`, { reject_reason: reason || null })
