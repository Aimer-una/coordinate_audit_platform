<script setup>
import { onMounted, ref } from 'vue'
import { usePagedList } from '@/composables/usePagination'
import { useRouter } from 'vue-router'
import { Trophy } from '@element-plus/icons-vue'
import { listMyTeams } from '@/api/team'

const router = useRouter()
// 每页 6 个队伍卡片（一行 3 个，正好两行）
const PAGE_SIZE = 6
// 按队伍状态筛选：需要我处理的（未提交 / 被驳回）放前面
const STATUS_TABS = [
  { value: 'teacher_reject', label: '已驳回' },
  { value: 'draft', label: '未提交' },
  { value: 'submitted', label: '已提交' },
  { value: 'teacher_pass', label: '已通过' },
  { value: '', label: '全部' },
]
const activeStatus = ref('') // '' = 全部

// 数据由后端按页返回，每次只取当前页
const { items: teams, total: pagedTotal, page, loading, go } = usePagedList(
  (paging) => listMyTeams(paging, activeStatus.value),
  PAGE_SIZE,
)

// 切换状态页签后回到第 1 页
function switchTab() {
  go(1)
}


const ROLE = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }

// 成员按 队长→队友→导师 排序展示
const sortedMembers = (team) =>
  [...team.members].sort((a, b) => (ROLE_ORDER[a.member_role] ?? 9) - (ROLE_ORDER[b.member_role] ?? 9))

// 队伍自己的申报状态（apply_status）。卡片上以此为主，学生不用点进详情就知道有没有被驳回
const APPLY_STATUS = {
  draft: { label: '未提交', type: 'info' },
  submitted: { label: '已提交', type: 'warning' }, // 等指导老师处理
  teacher_pass: { label: '已通过', type: 'success' },
  teacher_reject: { label: '已驳回', type: 'danger' },
}
// 比赛到了这两个阶段，评审就算结束（和后端排行榜的规则一致）
const FINISHED_PHASES = ['已结束', '已关闭']

// 卡片右上角显示的状态：申报已通过并且比赛评审结束了，就显示「已结束」
const finished = (t) => t.apply_status === 'teacher_pass' && FINISHED_PHASES.includes(t.comp_phase)
const teamStatus = (t) => (finished(t) ? { label: '已结束', type: 'info' } : APPLY_STATUS[t.apply_status] || { label: t.apply_status, type: 'info' })

function goDetail(t) {
  router.push({ name: 'teamDetail', params: { teamId: t.id } })
}


onMounted(() => go(1))
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div class="header-text">
        <h2 class="page-title">我的队伍</h2>
        <p class="page-desc">我以队长、队友或指导老师身份加入的所有队伍</p>
      </div>
      <el-button class="create-btn" type="primary" round :icon="'Plus'" @click="router.push({ name: 'teamCreate' })">
        创建队伍
      </el-button>
    </div>

    <el-tabs v-model="activeStatus" class="status-tabs" @tab-change="switchTab">
      <el-tab-pane v-for="tab in STATUS_TABS" :key="tab.value" :label="tab.label" :name="tab.value" />
    </el-tabs>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && pagedTotal === 0 && activeStatus" description="该状态下暂无队伍" />
      <el-empty v-else-if="!loading && pagedTotal === 0" description="还没有加入任何队伍">
        <el-button type="primary" class="empty-btn" @click="router.push('/student/competitions')">
          去比赛列表看看
        </el-button>
      </el-empty>

      <div v-else class="team-grid">
        <el-card v-for="t in teams" :key="t.id" class="team-card" shadow="hover">
          <div class="team-head">
            <span class="team-icon"><el-icon :size="16"><Trophy /></el-icon></span>
            <h3 class="team-name">{{ t.team_name }}</h3>
            <span class="status-area">
              <!-- 评审结束后显示这支队伍的最终分数 -->
              <span v-if="finished(t) && t.final_score != null" class="score-chip">总分 {{ t.final_score }}</span>
              <el-tag :type="teamStatus(t).type" size="small" effect="dark" round>{{ teamStatus(t).label }}</el-tag>
            </span>
          </div>
          <div class="comp-line">
            <template v-if="t.comp_name">
              <span class="comp-label">已关联比赛：</span>
              <span class="comp-name-text">{{ t.comp_name }}</span>
              <!-- 比赛阶段是次要信息：知道还能不能提交申报就够了 -->
              <span v-if="t.comp_phase" class="comp-phase">比赛阶段：{{ t.comp_phase }}</span>
              <el-button
                v-if="t.my_role === 'leader' && t.apply_status === 'draft' && !t.comp_id"
                link
                type="primary"
                size="small"
                @click.stop="goDetail(t)"
              >
                去选择比赛
              </el-button>
            </template>
            <span v-else class="comp-none">暂未关联比赛项目</span>
          </div>
          <!-- 被驳回：理由直接显示在卡片上，不用点进详情才知道为什么 -->
          <div v-if="t.apply_status === 'teacher_reject'" class="reject-box">
            <div class="reject-title">驳回理由</div>
            <div class="reject-text">{{ t.reject_reason || '指导老师没有填写理由' }}</div>
          </div>
          <div class="members">
            <div
              v-for="m in sortedMembers(t)"
              :key="m.user_id"
              class="member"
            >
              <span class="member-name">{{ m.real_name }}</span>
              <el-tag :type="ROLE[m.member_role]?.type || 'info'" size="small" effect="plain">
                {{ ROLE[m.member_role]?.label || m.member_role }}
              </el-tag>
            </div>
          </div>
          <div class="card-footer">
            <el-button text bg @click="goDetail(t)">
              查看详情
            </el-button>
            <el-button
              v-if="t.my_role === 'leader' && t.apply_status === 'teacher_reject'"
              type="primary"
              round
              size="small"
              @click="goDetail(t)"
            >
              去修改
            </el-button>
          </div>
        </el-card>
      </div>
    <!-- 分页：每翻一页向后端请求一次 -->
    <div v-if="pagedTotal > PAGE_SIZE" class="pagination">
      <el-pagination
        :current-page="page"
        :page-size="PAGE_SIZE"
        :total="pagedTotal"
        layout="prev, pager, next"
        :hide-on-single-page="false"
        @current-change="go"
      />
    </div>
    </div>
  </div>
</template>

<style scoped>
.status-tabs {
  margin-bottom: 14px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 18px;
}

/* 页头右侧的主按钮，和管理员端「创建比赛」一个样式 */
.create-btn {
  padding-right: 20px;
  padding-left: 20px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.create-btn:hover {
  opacity: 0.9;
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

.team-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
  gap: 16px;
}

.team-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
  transition: transform 0.2s;
}

.team-card:hover {
  transform: translateY(-3px);
}

:deep(.el-card__body) {
  padding: 20px 22px;
}

.team-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.team-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  flex-shrink: 0;
}

.team-name {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 状态标签靠右 */
.status-area {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  flex-shrink: 0;
}

/* 评审结束后的最终分数 */
.score-chip {
  padding: 3px 10px;
  font-size: 13px;
  font-weight: 700;
  color: #3730a3;
  background: #eef2ff;
  border-radius: 999px;
}

.comp-phase {
  padding: 2px 8px;
  color: #6b7280;
  background: #eef0f4;
  border-radius: 6px;
  font-size: 12px;
}

.comp-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 10px 12px;
  margin-bottom: 12px;
  background: #f8fafc;
  border-radius: 10px;
  font-size: 13px;
}

.comp-label {
  color: #6b7280;
}

.comp-name-text {
  color: #1f2937;
  font-weight: 600;
}

.comp-none {
  color: #9ca3af;
}

/* 驳回理由：浅红底，和「已驳回」标签呼应 */
.reject-box {
  padding: 10px 12px;
  margin-bottom: 12px;
  background: #fef2f2;
  border-left: 3px solid #ef4444;
  border-radius: 10px;
}

.reject-title {
  margin-bottom: 4px;
  font-size: 12px;
  font-weight: 600;
  color: #dc2626;
}

.reject-text {
  font-size: 13px;
  line-height: 1.6;
  color: #7f1d1d;
  word-break: break-word;
}

.members {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.member {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 10px;
  background: #f8fafc;
  border-radius: 8px;
}

.member-name {
  font-size: 13px;
  color: #374151;
}

.card-footer {
  display: flex;
  justify-content: flex-end;
  padding-top: 12px;
  margin-top: 12px;
  border-top: 1px solid #f1f5f9;
}

.empty-btn {
  margin-top: 12px;
}

/* 分页：居中，卡片下面留一点距离 */
.pagination {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}
</style>
