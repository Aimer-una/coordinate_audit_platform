<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Download, Warning } from '@element-plus/icons-vue'
import { downloadRankingExcel, getCompetitionRanking } from '@/api/competition'
import { getUser } from '@/utils/auth'

const route = useRoute()
const router = useRouter()
const compId = Number(route.params.compId)
const role = getUser().role
const isAdmin = role === 'admin'

const loading = ref(false)
const exporting = ref(false)
const ranking = ref(null)

// 返回按钮去哪：管理员回竞赛管理，学生和老师回「比赛排名」列表
const backTo = computed(() =>
  isAdmin ? { name: 'competitions' } : { name: role === 'teacher' ? 'teacherRankings' : 'studentRankings' },
)

const PHASE = {
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}
const fmt = (v) => (v ? String(v).replace('T', ' ').slice(0, 16) : '未设置')
const fmtScore = (v) => (v === null || v === undefined ? '--' : Number(v).toFixed(2))

const teams = computed(() => ranking.value?.teams ?? [])
// 前三名单独做成领奖台卡片；并列时可能多于三支，最多展示三支
const podium = computed(() => teams.value.filter((t) => t.rank !== null && t.rank <= 3).slice(0, 3))
const MEDAL = { 1: '冠军', 2: '亚军', 3: '季军' }

// 队员和指导老师分开展示：成员列表里 member_role 为 teacher 的是指导老师
const studentsOf = (team) =>
  team.members.filter((m) => m.member_role !== 'teacher').map((m) => m.real_name).join('、')
const teachersOf = (team) =>
  team.members.filter((m) => m.member_role === 'teacher').map((m) => m.real_name).join('、')

// 管理员看每个评委的总分；评委顺序取第一支队伍上的 judge_scores
const judges = computed(() => teams.value[0]?.judge_scores ?? [])

// 某支队伍上某位评委的打分情况（管理员明细表用）
function judgeScoreOf(team, judgeUserId) {
  return team.judge_scores.find((s) => s.judge_user_id === judgeUserId) || { scored: false, total: null }
}

async function fetchRanking() {
  loading.value = true
  try {
    const data = await getCompetitionRanking(compId)
    ranking.value = data
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    loading.value = false
  }
}

async function handleExport() {
  exporting.value = true
  try {
    await downloadRankingExcel(compId, ranking.value.comp_name)
  } catch (e) {
    ElMessage.error(e.message || '导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(fetchRanking)
</script>

<template>
  <div v-loading="loading" class="page">
    <template v-if="ranking">
      <!-- 头部：返回 + 比赛信息 -->
      <div class="page-header">
        <el-button class="back-btn" link :icon="ArrowLeft" @click="router.push(backTo)">返回</el-button>
        <div class="title-line">
          <h2 class="page-title">{{ ranking.comp_name }}</h2>
          <el-tag :type="PHASE[ranking.phase]?.type || 'info'" effect="light">{{ ranking.phase }}</el-tag>
        </div>
        <p class="page-desc">评审时间 {{ fmt(ranking.review_start) }} ~ {{ fmt(ranking.review_end) }}</p>
      </div>

      <!-- 管理员在评审结束前就能进来，这时排名还会变 -->
      <div v-if="!ranking.finished" class="notice-bar">
        <el-icon :size="15"><Warning /></el-icon>
        <span>评审还没有结束，评委还在打分，下面的排名会实时变化</span>
      </div>

      <!-- 概览 -->
      <div class="stats">
        <div class="stat">
          <span class="stat-num">{{ teams.length }}</span>
          <span class="stat-label">参赛队伍</span>
        </div>
        <div class="stat">
          <span class="stat-num">{{ ranking.judge_count }}</span>
          <span class="stat-label">评委人数</span>
        </div>
        <div class="stat">
          <span class="stat-num">{{ fmtScore(ranking.total_max) }}</span>
          <span class="stat-label">总分满分</span>
        </div>
        <div class="stat stat--wide">
          <span class="stat-label">评分指标</span>
          <span class="stat-criteria">
            {{ ranking.criteria.map((c) => `${c.criterion_name} ${c.score_max}`).join(' · ') || '未设置' }}
          </span>
        </div>
      </div>

      <!-- 领奖台：前三名 -->
      <div v-if="podium.length" class="podium">
        <div v-for="t in podium" :key="t.team_id" class="podium-card">
          <span class="podium-medal" :class="`podium-medal--${t.rank}`">{{ MEDAL[t.rank] }}</span>
          <div class="podium-body">
            <h3 class="podium-name">{{ t.team_name }}</h3>
            <p class="podium-members">{{ studentsOf(t) || '暂无成员' }}</p>
            <p v-if="teachersOf(t)" class="podium-teacher">指导老师：{{ teachersOf(t) }}</p>
          </div>
          <div class="podium-score">
            <span class="podium-num">{{ fmtScore(t.final_score) }}</span>
            <span class="podium-unit">分</span>
          </div>
        </div>
      </div>

      <!-- 完整榜单 -->
      <div class="card">
        <div class="card-head">
          <h3 class="card-title">完整榜单</h3>
          <span class="card-hint">最终分数 = 各评委总分的平均值；同分并列</span>
          <el-button
            class="export-btn"
            type="primary"
            round
            :icon="Download"
            :loading="exporting"
            :disabled="teams.length === 0"
            @click="handleExport"
          >
            导出 Excel
          </el-button>
        </div>

        <el-empty v-if="teams.length === 0" description="这场比赛还没有通过审核的队伍" :image-size="90" />
        <el-empty
          v-else-if="teams.every((t) => t.rank === null)"
          description="还没有评委打完分，暂时没有排名"
          :image-size="90"
        />

        <el-table v-else :data="teams" stripe>
          <el-table-column label="名次" width="90" align="center">
            <template #default="{ row }">
              <span v-if="row.rank !== null" class="rank-badge" :class="`rank-badge--${row.rank <= 3 ? row.rank : 'n'}`">
                {{ row.rank }}
              </span>
              <span v-else class="rank-none">未评</span>
            </template>
          </el-table-column>
          <el-table-column prop="team_name" label="队伍" min-width="180" show-overflow-tooltip />
          <el-table-column label="队员" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">{{ studentsOf(row) || '-' }}</template>
          </el-table-column>
          <el-table-column label="指导老师" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">{{ teachersOf(row) || '-' }}</template>
          </el-table-column>
          <el-table-column label="最终分数" width="120" align="center">
            <template #default="{ row }">
              <span class="score" :class="{ 'score--empty': row.final_score === null }">
                {{ fmtScore(row.final_score) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="已评" width="90" align="center">
            <template #default="{ row }">{{ row.scored_count }} / {{ row.judge_count }}</template>
          </el-table-column>

          <!-- 只有管理员能看每个评委给的总分 -->
          <template v-if="isAdmin">
            <el-table-column
              v-for="j in judges"
              :key="j.judge_user_id"
              :label="j.judge_name"
              width="120"
              align="center"
            >
              <template #default="{ row }">
                <span v-if="judgeScoreOf(row, j.judge_user_id).scored" class="judge-score">
                  {{ fmtScore(judgeScoreOf(row, j.judge_user_id).total) }}
                </span>
                <el-tag v-else type="info" size="small" effect="plain">未评</el-tag>
              </template>
            </el-table-column>
          </template>
        </el-table>
      </div>
    </template>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 200px;
}

.page-header {
  margin-bottom: 2px;
}

.back-btn {
  margin-bottom: 6px;
  color: #6b7280;
}

.back-btn:hover {
  color: #1d4ed8;
}

.title-line {
  display: flex;
  align-items: center;
  gap: 10px;
}

.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: #1f2937;
}

.page-desc {
  margin: 6px 0 0;
  font-size: 13px;
  color: #9ca3af;
}

.notice-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  font-size: 13px;
  color: #b45309;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 10px;
}

/* ---------- 概览 ---------- */
.stats {
  display: grid;
  grid-template-columns: repeat(3, 140px) minmax(0, 1fr);
  gap: 16px;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 18px;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.stat--wide {
  justify-content: center;
}

.stat-num {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.1;
  color: #1d4ed8;
}

.stat-label {
  font-size: 12px;
  color: #9ca3af;
}

.stat-criteria {
  font-size: 13px;
  line-height: 1.6;
  color: #4b5563;
}

/* ---------- 领奖台 ---------- */
.podium {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
}

.podium-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.podium-medal {
  flex-shrink: 0;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 600;
  color: #1d4ed8;
  background: #eef2ff;
  border-radius: 999px;
}

.podium-medal--2 {
  color: #4f46e5;
  background: #f1efff;
}

.podium-medal--3 {
  color: #6b7280;
  background: #f3f4f6;
}

.podium-body {
  flex: 1;
  min-width: 0;
}

.podium-name {
  overflow: hidden;
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.podium-members,
.podium-teacher {
  overflow: hidden;
  margin: 3px 0 0;
  font-size: 12px;
  color: #9ca3af;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.podium-score {
  display: flex;
  align-items: baseline;
  gap: 3px;
  flex-shrink: 0;
}

.podium-num {
  font-size: 28px;
  font-weight: 700;
  line-height: 1;
  color: #1d4ed8;
}

.podium-unit {
  font-size: 12px;
  color: #9ca3af;
}

/* ---------- 完整榜单 ---------- */
.card {
  padding: 20px 22px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 14px;
}

.card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
}

.card-hint {
  font-size: 12px;
  color: #9ca3af;
}

/* 靠右放，和左边的标题、说明隔开 */
.export-btn {
  margin-left: auto;
  padding-right: 18px;
  padding-left: 18px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.rank-badge {
  display: inline-grid;
  place-items: center;
  width: 30px;
  height: 30px;
  font-size: 14px;
  font-weight: 700;
  color: #1d4ed8;
  background: #eef2ff;
  border-radius: 50%;
}

.rank-badge--2 {
  color: #4f46e5;
  background: #f1efff;
}

.rank-badge--3 {
  color: #6b7280;
  background: #f3f4f6;
}

.rank-badge--n {
  font-weight: 600;
  color: #6b7280;
  background: #f8fafc;
}

.rank-none {
  font-size: 12px;
  color: #c0c4cc;
}

.score {
  font-size: 16px;
  font-weight: 700;
  color: #1d4ed8;
}

.score--empty {
  font-weight: 400;
  color: #c0c4cc;
}

.judge-score {
  font-size: 14px;
  color: #4b5563;
}

@media (max-width: 960px) {
  .stats {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
