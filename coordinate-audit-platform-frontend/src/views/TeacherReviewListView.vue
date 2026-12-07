<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Trophy } from '@element-plus/icons-vue'
import { listTeacherTeams } from '@/api/team'
import { usePagedList } from '@/composables/usePagination'

const router = useRouter()
const activeStatus = ref('submitted')

// 状态过滤 tab：submitted 是待审核，放最前面；草稿=学生还没提交，老师能看到才能及时提醒
const STATUS_TABS = [
  { value: 'submitted', label: '待审核' },
  { value: 'teacher_pass', label: '已通过' },
  { value: 'teacher_reject', label: '已驳回' },
  { value: 'draft', label: '草稿中' },
  { value: '', label: '全部' },
]

const STATUS_TAG = {
  draft: { label: '草稿', type: 'info' },
  submitted: { label: '待审核', type: 'warning' },
  teacher_pass: { label: '已通过', type: 'success' },
  teacher_reject: { label: '已驳回', type: 'danger' },
}

const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }
const sortedMembers = (team) =>
  [...team.members].sort((a, b) => (ROLE_ORDER[a.member_role] ?? 9) - (ROLE_ORDER[b.member_role] ?? 9))

const PHASE = {
  未发布: { type: 'info' },
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}

// 每页 6 个队伍卡片（一行 3 个两行）
const PAGE_SIZE = 6

// 这个接口一次返回当前状态下的全部队伍，这里按页码截取其中 6 条
async function loadPage({ page, page_size }) {
  const list = await listTeacherTeams(activeStatus.value || undefined)
  const start = (page - 1) * page_size
  return { items: list.slice(start, start + page_size), total: list.length }
}

const { items: teams, total, page, loading, fetchPage, go } = usePagedList(loadPage, PAGE_SIZE)

// 切换状态页签后回到第 1 页
function switchTab() {
  go(1)
}

function goDetail(team) {
  router.push(`/teacher/review/${team.id}`)
}

onMounted(() => fetchPage())
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div class="header-text">
        <h2 class="page-title">申报审核</h2>
        <p class="page-desc">我指导的队伍及申报审核状态</p>
      </div>
    </div>

    <el-tabs v-model="activeStatus" class="status-tabs" @tab-change="switchTab">
      <el-tab-pane
        v-for="tab in STATUS_TABS"
        :key="tab.value"
        :label="tab.label"
        :name="tab.value"
      />
    </el-tabs>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && total === 0" description="该状态下暂无队伍" />

      <div v-else class="team-grid">
        <el-card v-for="t in teams" :key="t.id" class="team-card" shadow="hover" @click="goDetail(t)">
          <div class="team-head">
            <span class="team-icon"><el-icon :size="16"><Trophy /></el-icon></span>
            <h3 class="team-name">{{ t.team_name }}</h3>
            <el-tag :type="STATUS_TAG[t.apply_status]?.type || 'info'" size="small" class="status-tag">
              {{ STATUS_TAG[t.apply_status]?.label || t.apply_status }}
            </el-tag>
          </div>
          <div class="comp-line">
            <span class="comp-name-text">{{ t.comp_name }}</span>
            <el-tag :type="PHASE[t.comp_phase]?.type || 'info'" size="small">{{ t.comp_phase }}</el-tag>
          </div>
          <div class="members">
            <div v-for="m in sortedMembers(t)" :key="m.user_id" class="member">
              <span class="member-name">{{ m.real_name }}</span>
              <el-tag
                :type="m.member_role === 'teacher' ? 'success' : m.member_role === 'leader' ? 'primary' : 'info'"
                size="small"
                effect="plain"
              >
                {{ m.member_role === 'leader' ? '队长' : m.member_role === 'member' ? '队友' : '指导老师' }}
              </el-tag>
            </div>
          </div>
          <div v-if="t.apply_status === 'teacher_reject' && t.reject_reason" class="reject-line">
            驳回理由：{{ t.reject_reason }}
          </div>
          <div class="go-detail">点击查看审核详情 →</div>
        </el-card>
      </div>

      <!-- 分页：数据不足一页（6 条）时不显示 -->
      <div v-if="total > PAGE_SIZE" class="pagination">
        <el-pagination
          :current-page="page"
          :page-size="PAGE_SIZE"
          :total="total"
          layout="prev, pager, next"
          @current-change="go"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 分页：居中 */
.pagination {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}

.page-header {
  margin-bottom: 14px;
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

.status-tabs {
  margin-bottom: 14px;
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
  cursor: pointer;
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
  flex: 1;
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

.comp-name-text {
  color: #1f2937;
  font-weight: 600;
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

.reject-line {
  margin-top: 10px;
  padding: 8px 10px;
  background: #fef2f2;
  border-radius: 8px;
  font-size: 12px;
  color: #b91c1c;
}

.go-detail {
  margin-top: 12px;
  font-size: 12px;
  color: #1d4ed8;
  text-align: right;
}
</style>
