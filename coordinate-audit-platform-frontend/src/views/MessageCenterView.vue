<script setup>
import { computed, onMounted, ref } from 'vue'
import { usePagedList } from '@/composables/usePagination'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Flag, UserFilled } from '@element-plus/icons-vue'
import { acceptInvitation, listMessages, markAllRead, rejectInvitation } from '@/api/message'
import { getUser } from '@/utils/auth'
import { refreshUnread } from '@/utils/messageBadge'

const router = useRouter()
const handlingId = ref(null) // 正在同意/拒绝的那条消息 id
const dialogVisible = ref(false)
const dialogMode = ref('accept') // accept 同意确认 / reject 拒绝
const rejectReason = ref('')
const current = ref(null) // 弹窗对应的那条消息

const ROLE_LABEL = { member: '队友', teacher: '指导老师' }
const STATUS = {
  pending: { label: '待确认', type: 'warning' },
  accepted: { label: '已同意', type: 'success' },
  rejected: { label: '已拒绝', type: 'info' },
  cancelled: { label: '已撤回', type: 'info' },
  expired: { label: '已失效', type: 'info' },
  left: { label: '已退出', type: 'info' },
  kicked: { label: '已移出', type: 'info' },
}

const formatTime = (v) => (v ? v.replace('T', ' ').slice(0, 16) : '')

// 老师同意入队后去审核页看这支队伍，学生去队伍详情页
function goTeam(m) {
  if (!m.team_id) return
  router.push(
    getUser()?.role === 'teacher'
      ? { name: 'teacherReviewDetail', params: { teamId: m.team_id } }
      : { name: 'teamDetail', params: { teamId: m.team_id } },
  )
}

// 一条邀请的说明文字：比赛名不存库，按队伍当前关联的比赛现拼
function inviteText(m) {
  return `${m.sender_name || '队长'} 邀请你以${ROLE_LABEL[m.invite_role] || m.invite_role}身份加入队伍`
}


function openDialog(m, mode) {
  current.value = m
  dialogMode.value = mode
  rejectReason.value = ''
  dialogVisible.value = true
}

async function handleConfirm() {
  const m = current.value
  if (!m) return
  handlingId.value = m.id
  try {
    if (dialogMode.value === 'accept') {
      await acceptInvitation(m.id)
      ElMessage.success(`已加入队伍「${m.team_name}」`)
    } else {
      // 理由选填：留空也能拒绝
      await rejectInvitation(m.id, rejectReason.value.trim())
      ElMessage.success('已拒绝邀请')
    }
    dialogVisible.value = false
    await reload()
    await refreshUnread()
  } catch {
    // 错误提示已在拦截器里弹出（比如你已参加过该比赛的另一支队伍）
    await reload()
  } finally {
    handlingId.value = null
  }
}

async function handleReadAll() {
  try {
    await markAllRead()
    await reload()
    await refreshUnread()
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

// 每页 10 条消息
const PAGE_SIZE = 10
// 数据由后端按页返回（待处理的邀请排在最前）；total 是消息总条数
const { items, total: pagedTotal, page, loading, fetchPage, reload, go } = usePagedList(listMessages, PAGE_SIZE)

onMounted(() => {
  fetchPage()
  refreshUnread()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div class="header-text">
        <h2 class="page-title">我的消息</h2>
        <p class="page-desc">
          入队邀请需要你同意或拒绝；同意前请确认自己没有参加同一比赛的其它队伍
        </p>
      </div>
      <el-button :disabled="!pagedTotal" @click="handleReadAll">全部标为已读</el-button>
    </div>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && pagedTotal === 0" description="暂时没有消息" />

      <div v-else class="msg-list">
        <div
          v-for="m in items"
          :key="m.id"
          class="msg-card"
          :class="{ 'msg-card--pending': m.status === 'pending', 'msg-card--unread': !m.is_read }"
        >
          <span class="msg-icon" :class="`msg-icon--${m.status}`">
            <el-icon :size="18">
              <Flag v-if="m.msg_type === 'team_invite'" />
              <UserFilled v-else />
            </el-icon>
          </span>

          <div class="msg-body">
            <div class="msg-title-row">
              <!-- 邀请：按队伍信息现拼；退出 / 被移出：后端存好的一句话 -->
              <span class="msg-title">{{ m.msg_type === 'team_invite' ? inviteText(m) : m.content }}</span>
              <el-tag
                v-if="m.msg_type === 'team_invite'"
                :type="STATUS[m.status]?.type || 'info'"
                size="small"
                effect="light"
              >
                {{ STATUS[m.status]?.label || m.status }}
              </el-tag>
              <span v-if="!m.is_read" class="unread-dot" title="未读" />
            </div>
            <div class="msg-desc">
              队伍「<span v-if="m.status !== 'notified'" class="link" @click="goTeam(m)">{{ m.team_name || '（队伍已删除）' }}</span
              ><span v-else>{{ m.team_name || '（队伍已删除）' }}</span
              >」<template v-if="m.msg_type === 'team_invite' && m.comp_id">· 参加「{{ m.comp_name }}」</template>
            </div>
            <div v-if="m.msg_type === 'team_invite' && m.status === 'rejected' && m.reject_reason" class="msg-note">
              你的拒绝理由：{{ m.reject_reason }}
            </div>
            <div v-else-if="m.status === 'cancelled'" class="msg-note">队长已撤回这条邀请</div>
            <div v-else-if="m.status === 'left'" class="msg-note">你已退出这支队伍</div>
            <div v-else-if="m.status === 'kicked'" class="msg-note">你已被队长移出队伍</div>
            <div v-else-if="m.status === 'expired'" class="msg-note">
              队伍已提交申报或比赛已过报名期，这条邀请不能再处理
            </div>
            <div class="msg-time">
              {{ formatTime(m.create_time) }}<template v-if="m.handle_time">
                · 处理于 {{ formatTime(m.handle_time) }}</template
              >
            </div>
          </div>

          <div v-if="m.status === 'pending'" class="msg-actions">
            <el-button
              type="primary"
              size="small"
              :loading="handlingId === m.id && dialogMode === 'accept'"
              @click="openDialog(m, 'accept')"
            >
              同意
            </el-button>
            <el-button size="small" plain @click="openDialog(m, 'reject')">拒绝</el-button>
          </div>
        </div>
      </div>
    <!-- 分页：每翻一页向后端请求一次 -->
    <div v-if="pagedTotal > PAGE_SIZE" class="pagination">
      <el-pagination
        :current-page="page"
        :page-size="PAGE_SIZE"
        :total="pagedTotal"
        layout="prev, pager, next"
        @current-change="go"
      />
    </div>
    </div>

    <!-- 同意：先确认一次；拒绝：理由选填 -->
    <el-dialog v-model="dialogVisible" width="440px" class="msg-dialog" :show-close="false">
      <div class="dialog-body">
        <span class="dialog-badge" :class="dialogMode === 'accept' ? '' : 'dialog-badge--reject'">
          <el-icon :size="20"><UserFilled /></el-icon>
        </span>
        <template v-if="dialogMode === 'accept'">
          <h3 class="dialog-title">同意加入「{{ current?.team_name }}」？</h3>
          <p class="dialog-desc">
            你将以{{ ROLE_LABEL[current?.invite_role] || current?.invite_role }}身份加入这支队伍<template
              v-if="current?.comp_id"
            >
              ，参加「{{ current?.comp_name }}」。同一比赛每人只能参加一支队伍
            </template>
            。
          </p>
        </template>
        <template v-else>
          <h3 class="dialog-title">拒绝这条邀请？</h3>
          <p class="dialog-desc">可以留一句话告诉队长原因（不填也能拒绝）。</p>
          <el-input
            v-model="rejectReason"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
            placeholder="拒绝理由（选填）"
          />
        </template>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialogVisible = false">再想想</el-button>
          <el-button
            :type="dialogMode === 'accept' ? 'primary' : 'danger'"
            :loading="handlingId === current?.id"
            @click="handleConfirm"
          >
            {{ dialogMode === 'accept' ? '确认加入' : '确认拒绝' }}
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page {
  max-width: 860px;
  margin: 0 auto;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.page-title {
  margin: 0 0 6px;
  font-size: 20px;
  font-weight: 700;
  color: #1f2937;
}

.page-desc {
  margin: 0;
  font-size: 13px;
  color: #9ca3af;
}

.msg-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.msg-card {
  display: flex;
  gap: 14px;
  padding: 18px 20px;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 4px 18px rgba(23, 37, 90, 0.06);
}

/* 待处理的邀请：淡蓝底 + 左侧蓝色竖条，和处理过的区分开 */
.msg-card--pending {
  background: #f5f8ff;
  box-shadow: inset 3px 0 0 #1d4ed8, 0 4px 18px rgba(23, 37, 90, 0.06);
}

.msg-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  color: #fff;
  background: #cbd5e1;
  flex-shrink: 0;
}

.msg-icon--pending {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.msg-icon--accepted {
  background: linear-gradient(135deg, #16a34a, #22c55e);
}

.msg-icon--rejected {
  background: #94a3b8;
}

.msg-body {
  flex: 1;
  min-width: 0;
}

.msg-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.msg-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
}

.unread-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ef4444;
}

.msg-desc {
  margin-top: 6px;
  font-size: 13px;
  color: #4b5563;
}

.link {
  color: #1d4ed8;
  cursor: pointer;
}

.link:hover {
  text-decoration: underline;
}

.msg-note {
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}

.msg-time {
  margin-top: 8px;
  font-size: 12px;
  color: #c0c4cc;
}

.msg-actions {
  display: flex;
  align-items: center;
  gap: 0;
  flex-shrink: 0;
}

/* 弹窗：和其它页面的蓝色风格一致 */
:deep(.msg-dialog) {
  border-radius: 16px;
}

.dialog-body {
  padding: 8px 4px 0;
  text-align: center;
}

.dialog-badge {
  display: inline-grid;
  place-items: center;
  width: 48px;
  height: 48px;
  margin-bottom: 12px;
  border-radius: 50%;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.dialog-badge--reject {
  background: linear-gradient(135deg, #ef4444, #f97316);
}

.dialog-title {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.dialog-desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: #6b7280;
}

.dialog-body :deep(.el-textarea) {
  margin-top: 14px;
  text-align: left;
}

.dialog-footer {
  display: flex;
  justify-content: center;
  gap: 12px;
}

.dialog-footer .el-button--primary {
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.dialog-footer .el-button--danger {
  border: none;
  background: linear-gradient(135deg, #ef4444, #f97316);
}

/* 分页：居中，消息列表下面留一点距离 */
.pagination {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}
</style>
