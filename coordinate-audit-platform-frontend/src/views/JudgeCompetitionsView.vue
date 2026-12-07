<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { CircleCheck, Clock, Close, EditPen, Medal } from '@element-plus/icons-vue'
import { listCompetitionCriteria, listJudgingCompetitions } from '@/api/competition'

const router = useRouter()
const loading = ref(false)
const competitions = ref([])

// 阶段旁边的一句说明，让评委一眼知道这场比赛现在能不能评
const PHASE_HINT = {
  未开始: '还没开始申报',
  报名中: '队伍还在报名，暂时不能打分',
  待评审: '等待评审开始',
  评审中: '评审进行中，请尽快完成打分',
  已结束: '评审已结束',
  已关闭: '比赛已关闭',
}
const FINISHED = ['已结束', '已关闭']
// 四块统计各自用的图标
const STAT_ICONS = { all: Medal, reviewing: EditPen, waiting: Clock, finished: CircleCheck }
const PHASE_ORDER = ['评审中', '待评审', '已结束', '已关闭', '报名中', '未开始', '未发布']

const isFinished = (c) => FINISHED.includes(c.phase)
const countPhase = (phases) => competitions.value.filter((c) => [].concat(phases).includes(c.phase)).length

// 顶部四块统计：每一块对应哪些阶段（null 表示全部）
const STATS = [
  { key: 'all', phases: null, label: '全部评审比赛' },
  { key: 'reviewing', phases: ['评审中'], label: '评审中 · 现在可以打分' },
  { key: 'waiting', phases: ['待评审'], label: '待评审' },
  { key: 'finished', phases: FINISHED, label: '已结束' },
]
// 当前选中哪一块，始终有一块是选中的；进页面默认是「全部评审比赛」
const activeStat = ref('all')

// 点一块就选中它，下面的比赛列表只显示这个阶段的
function selectStat(stat) {
  activeStat.value = stat.key
}

// 下面卡片列表显示的比赛
const visibleCompetitions = computed(() => {
  const stat = STATS.find((s) => s.key === activeStat.value)
  return stat.phases ? competitions.value.filter((c) => stat.phases.includes(c.phase)) : competitions.value
})

// 点一张卡片进入这场比赛的评审页打分
function goScore(row) {
  router.push({ name: 'teacherScore', params: { compId: row.comp_id } })
}

// 评分指标弹窗：只读，让评委打分前知道按什么标准评
const criteriaVisible = ref(false)
const criteriaLoading = ref(false)
const criteriaComp = ref({})
const criteria = ref([])
// 各项满分之和（后端也会算一份，这里前端现加，保证弹窗一打开就正确）
const totalMax = computed(() => criteria.value.reduce((sum, c) => sum + (Number(c.score_max) || 0), 0))

// 某一项占总分的比例：卡片顶部的蓝色细条，以及右侧的百分比
function share(c) {
  if (!totalMax.value) return 0
  return ((Number(c.score_max) || 0) / totalMax.value) * 100
}

function fmtShare(c) {
  const value = share(c)
  return Number.isInteger(value) ? `${value}%` : `${value.toFixed(1)}%`
}

async function openCriteria(row) {
  criteriaComp.value = row
  criteria.value = []
  criteriaVisible.value = true
  criteriaLoading.value = true
  try {
    const data = await listCompetitionCriteria(row.comp_id)
    criteria.value = data.items
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    criteriaLoading.value = false
  }
}

// 当前阶段（后端按时间现算返回）
const PHASE = {
  未发布: { type: 'info' },
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}

const fmt = (v) => (v ? v.replace('T', ' ').slice(0, 16) : '-')

async function fetchList() {
  loading.value = true
  try {
    // 评审中的排最前（评委现在要做的事），其次待评审、已结束
    competitions.value = (await listJudgingCompetitions()).sort(
      (a, b) => (PHASE_ORDER.indexOf(a.phase) + 1 || 99) - (PHASE_ORDER.indexOf(b.phase) + 1 || 99),
    )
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
        <h2 class="page-title">我的评审</h2>
        <p class="page-desc">我被管理员指定为评委的比赛。进入评审页后，要评完这场比赛的全部队伍</p>
      </div>
    </div>

    <!-- 顶部：按阶段统计我当评委的比赛有多少场。像页签一样用：点一块 = 只看这个阶段 -->
    <div v-loading="loading" class="stat-row">
      <div
        v-for="stat in STATS"
        :key="stat.key"
        class="stat-card"
        :class="{ 'stat-card--active': activeStat === stat.key }"
        role="button"
        tabindex="0"
        @click="selectStat(stat)"
        @keydown.enter="selectStat(stat)"
      >
        <span class="stat-icon"><el-icon :size="18"><component :is="STAT_ICONS[stat.key]" /></el-icon></span>
        <div>
          <div class="stat-num">{{ stat.phases ? countPhase(stat.phases) : competitions.length }}</div>
          <div class="stat-label">{{ stat.label }}</div>
        </div>
      </div>
    </div>

    <div v-loading="loading" class="list-area">
      <el-empty
        v-if="!loading && visibleCompetitions.length === 0"
        :description="competitions.length ? '这个阶段暂时没有比赛' : '你还没有被指定为任何比赛的评委'"
        :image-size="90"
      />

      <div v-else class="comp-grid">
        <div
          v-for="c in visibleCompetitions"
          :key="c.comp_id"
          class="comp-card"
          :class="{ 'comp-card--active': c.phase === '评审中' }"
          @click="goScore(c)"
        >
          <div class="comp-head">
            <el-tag :type="PHASE[c.phase]?.type || 'info'" effect="light" round>{{ c.phase }}</el-tag>
            <span class="comp-hint">{{ PHASE_HINT[c.phase] || '' }}</span>
          </div>
          <h3 class="comp-name">{{ c.comp_name }}</h3>

          <!-- 两个时间段：申报、评审 -->
          <div class="time-block">
            <div class="time-row">
              <span class="time-label">申报时间</span>
              <span class="time-value">{{ fmt(c.start_time) }} ~ {{ fmt(c.end_time) }}</span>
            </div>
            <div class="time-row">
              <span class="time-label">评审时间</span>
              <span class="time-value">{{ fmt(c.review_start) }} ~ {{ fmt(c.review_end) }}</span>
            </div>
          </div>

          <div class="comp-stats">
            <div class="stat-item">
              <span class="stat-value">{{ c.team_count }}</span>
              <span class="stat-name">支已提交队伍</span>
            </div>
            <div class="stat-divider" />
            <div class="stat-item">
              <span class="stat-value">{{ c.judge_count }}</span>
              <span class="stat-name">位评委</span>
            </div>
          </div>

          <div class="comp-actions">
            <el-button link type="primary" class="criteria-link" @click.stop="openCriteria(c)">评分标准</el-button>
            <el-button type="primary" class="score-btn" round @click.stop="goScore(c)">
              {{ isFinished(c) ? '查看评分' : '进入评审' }}
            </el-button>
          </div>
        </div>
      </div>
    </div>

    <!-- 评分指标：只读。让评委打分前知道按什么标准评 -->
    <el-dialog v-model="criteriaVisible" class="criteria-dialog" width="560px" :show-close="false" align-center>
      <template #header>
        <div class="setup-head">
          <span class="setup-badge"><el-icon :size="22"><Medal /></el-icon></span>
          <div class="setup-head-text">
            <div class="setup-title">评分指标</div>
            <p class="setup-sub">{{ criteriaComp.comp_name }}</p>
          </div>
          <button class="setup-close" type="button" aria-label="关闭" @click="criteriaVisible = false">
            <el-icon :size="16"><Close /></el-icon>
          </button>
        </div>
      </template>

      <div v-loading="criteriaLoading" class="criteria-body">
        <div class="crit-list">
          <div v-for="(c, i) in criteria" :key="c.id ?? i" class="crit-card">
            <div class="crit-rail"><div class="crit-bar" :style="{ width: `${share(c)}%` }" /></div>
            <div class="crit-head">
              <span class="crit-index">{{ i + 1 }}</span>
              <span class="crit-name">{{ c.criterion_name }}</span>
              <span class="crit-score">
                <b>{{ c.score_max }}</b>
                分
              </span>
              <span class="crit-share">占 {{ fmtShare(c) }}</span>
            </div>
            <p v-if="c.criterion_desc" class="crit-desc">{{ c.criterion_desc }}</p>
          </div>
        </div>

        <div class="crit-summary">
          <div class="summary-score">
            <span class="summary-num">{{ totalMax }}</span>
            <span class="summary-unit">分</span>
          </div>
          <div class="summary-text">
            <div class="summary-title">总分上限</div>
            <div class="summary-sub">共 {{ criteria.length }} 项 · 各项分数之和就是这位评委给的总分</div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="setup-footer">
          <el-button class="footer-primary" type="primary" round @click="criteriaVisible = false">我知道了</el-button>
        </div>
      </template>
    </el-dialog>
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

:global(.criteria-dialog) {
  overflow: hidden;
  border-radius: 20px;
}

:global(.criteria-dialog .el-dialog__header) {
  padding: 22px 26px 0;
  margin-right: 0;
  border-bottom: none;
}

:global(.criteria-dialog .el-dialog__body) {
  padding: 18px 26px 20px;
}

:global(.criteria-dialog .el-dialog__footer) {
  padding: 14px 26px 20px;
  border-top: 1px solid #f1f3f9;
}

/* ---------- 弹窗头 ---------- */
.setup-head {
  display: flex;
  align-items: center;
  gap: 14px;
}

.setup-badge {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border-radius: 14px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 8px 18px rgba(29, 78, 216, 0.28);
  flex-shrink: 0;
}

.setup-head-text {
  flex: 1;
  min-width: 0;
}

.setup-title {
  font-size: 18px;
  font-weight: 700;
  color: #1f2937;
}

.setup-sub {
  overflow: hidden;
  margin: 3px 0 0;
  font-size: 13px;
  color: #9ca3af;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.setup-close {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 50%;
  color: #9ca3af;
  background: #f3f4f6;
  cursor: pointer;
  transition: all 0.2s;
}

.setup-close:hover {
  color: #1d4ed8;
  background: #eef2ff;
}

/* ---------- 指标卡片 ---------- */
.criteria-body {
  min-height: 120px;
}

.crit-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.crit-card {
  position: relative;
  padding: 14px 16px;
  overflow: hidden;
  background: #fff;
  border: 1px solid #eef0f6;
  border-radius: 14px;
  box-shadow: 0 4px 14px rgba(23, 37, 90, 0.05);
}

/* 卡片顶部的蓝色细条：这一项满分占总分的比例 */
.crit-rail {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 3px;
  background: #f3f4f6;
}

.crit-bar {
  height: 100%;
  background: linear-gradient(90deg, #1d4ed8, #4f46e5);
}

.crit-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.crit-index {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  font-size: 13px;
  font-weight: 600;
  color: #1d4ed8;
  background: #eef2ff;
  border-radius: 8px;
  flex-shrink: 0;
}

.crit-name {
  flex: 1;
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.crit-share {
  font-size: 12px;
  color: #9ca3af;
  white-space: nowrap;
}

.crit-score {
  font-size: 12px;
  color: #6b7280;
  white-space: nowrap;
}

.crit-score b {
  font-size: 18px;
  font-weight: 700;
  color: #1d4ed8;
}

.crit-desc {
  margin: 8px 0 0 36px;
  font-size: 13px;
  line-height: 1.6;
  color: #6b7280;
}

/* ---------- 总分汇总 ---------- */
.crit-summary {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 18px;
  margin-top: 14px;
  background: linear-gradient(135deg, #eef2ff, #f5f7ff);
  border-radius: 14px;
}

.summary-score {
  display: flex;
  align-items: baseline;
  gap: 4px;
  padding-right: 16px;
  border-right: 1px solid #dbe0fe;
}

.summary-num {
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
  color: #1d4ed8;
}

.summary-unit {
  font-size: 13px;
  color: #3730a3;
}

.summary-title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.summary-sub {
  margin-top: 2px;
  font-size: 12px;
  color: #6b7280;
}

/* ---------- 底部按钮 ---------- */
.setup-footer {
  display: flex;
  justify-content: center;
}

.setup-footer .footer-primary {
  min-width: 140px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

/* ---------- 顶部统计 ---------- */
.stat-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin-bottom: 18px;
}

@media (max-width: 1100px) {
  .stat-row {
    grid-template-columns: repeat(2, 1fr);
  }
}

.stat-card {
  display: flex;
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
  align-items: center;
  gap: 14px;
  padding: 16px 20px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.06);
}

.stat-icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  color: #6b7280;
  background: #f3f4f6;
  border-radius: 13px;
  flex-shrink: 0;
}

/* 选中的那一块用蓝色突出 */
.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgba(23, 37, 90, 0.1);
}

.stat-card--active {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 10px 26px rgba(29, 78, 216, 0.28);
}

.stat-card--active .stat-icon {
  color: #1d4ed8;
  background: #fff;
}

.stat-card--active .stat-num,
.stat-card--active .stat-label {
  color: #fff;
}

.stat-num {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.1;
  color: #1f2937;
}

.stat-label {
  margin-top: 3px;
  font-size: 12px;
  color: #9ca3af;
}

/* ---------- 比赛卡片 ---------- */
.comp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 16px;
}

.comp-card {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: 20px 22px 18px;
  overflow: hidden;
  cursor: pointer;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.07);
  transition: transform 0.2s, box-shadow 0.2s;
}

/* 卡片顶部的细条：普通比赛是浅灰，评审中的是蓝色 */
.comp-card::before {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 4px;
  content: '';
  background: #e5e7eb;
}

.comp-card--active::before {
  background: linear-gradient(90deg, #1d4ed8, #4f46e5);
}

.comp-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 14px 34px rgba(23, 37, 90, 0.12);
}

.comp-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.comp-hint {
  overflow: hidden;
  font-size: 12px;
  color: #9ca3af;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.comp-name {
  display: -webkit-box;
  overflow: hidden;
  margin: 0 0 14px;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.4;
  color: #1f2937;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.time-block {
  padding: 12px 14px;
  background: #f8f9fc;
  border-radius: 12px;
}

.time-row {
  display: flex;
  gap: 10px;
  font-size: 12px;
  line-height: 2;
}

.time-label {
  color: #9ca3af;
  white-space: nowrap;
}

.time-value {
  color: #4b5563;
}

.comp-stats {
  display: flex;
  align-items: center;
  gap: 18px;
  margin: 14px 0 16px;
}

.stat-item {
  display: flex;
  align-items: baseline;
  gap: 4px;
}

.stat-value {
  font-size: 20px;
  font-weight: 700;
  color: #1d4ed8;
}

.stat-name {
  font-size: 12px;
  color: #6b7280;
}

.stat-divider {
  width: 1px;
  height: 16px;
  background: #e5e7eb;
}

/* 底部按钮贴着卡片底部：卡片高度不一样时按钮也在同一条线上 */
.comp-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
  margin-top: auto;
  border-top: 1px solid #f1f3f9;
}

.criteria-link {
  font-weight: 600;
}

.score-btn {
  padding-right: 18px;
  padding-left: 18px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}
</style>
