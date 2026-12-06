<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Trophy } from '@element-plus/icons-vue'
import { listMyTeams } from '@/api/team'

const router = useRouter()
const loading = ref(false)
const teams = ref([])

const ROLE = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }

// 成员按 队长→队友→导师 排序展示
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

async function fetchList() {
  loading.value = true
  try {
    teams.value = await listMyTeams()
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    loading.value = false
  }
}

onMounted(fetchList)
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div class="header-text">
        <h2 class="page-title">我的队伍</h2>
        <p class="page-desc">我以队长、队友或指导老师身份加入的所有队伍</p>
      </div>
    </div>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && teams.length === 0" description="还没有加入任何队伍">
        <el-button type="primary" class="empty-btn" @click="router.push('/student/competitions')">
          去比赛列表看看
        </el-button>
      </el-empty>

      <div v-else class="team-grid">
        <el-card v-for="t in teams" :key="t.id" class="team-card" shadow="hover">
          <div class="team-head">
            <span class="team-icon"><el-icon :size="16"><Trophy /></el-icon></span>
            <h3 class="team-name">{{ t.team_name }}</h3>
          </div>
          <div class="comp-line">
            <template v-if="t.comp_name">
              <span class="comp-label">已关联比赛：</span>
              <span class="comp-name-text">{{ t.comp_name }}</span>
              <el-tag :type="PHASE[t.comp_phase]?.type || 'info'" size="small">{{ t.comp_phase }}</el-tag>
              <el-button
                v-if="t.my_role === 'leader' && t.apply_status === 'draft' && !t.comp_id"
                link
                type="primary"
                size="small"
                @click.stop="router.push({ name: 'teamDetail', params: { teamId: t.id } })"
              >
                去选择比赛
              </el-button>
            </template>
            <span v-else class="comp-none">暂未关联比赛项目</span>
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
            <el-button text bg @click="router.push({ name: 'teamDetail', params: { teamId: t.id } })">
              查看详情
            </el-button>
          </div>
        </el-card>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page-header {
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
</style>
