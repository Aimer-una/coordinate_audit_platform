<script setup>
import { computed, onMounted, ref } from 'vue'
import { Calendar, Clock, EditPen, List, Promotion } from '@element-plus/icons-vue'
import { usePagedList } from '@/composables/usePagination'
import { useRouter } from 'vue-router'
import { listCompetitions } from '@/api/competition'
import { listMyTeams } from '@/api/team'

const router = useRouter()
// 每页 6 个卡片（一行 3 个，正好两行）
const PAGE_SIZE = 12 // 一页 12 场：宽屏 4 列 3 行（或 3 列 4 行），正好铺满一屏
// 顶部四块 + 全部：按阶段筛选。key 就是阶段名，'' 表示全部
const STATS = [
  { key: '', label: '全部比赛', icon: List },
  { key: '报名中', label: '报名中', icon: Promotion },
  { key: '评审中', label: '评审中', icon: EditPen },
  { key: '待评审', label: '待评审', icon: Clock },
  { key: '未开始', label: '未开始', icon: Calendar },
]
const activePhase = ref('') // 当前看哪个阶段，'' = 全部
const phaseCounts = ref({}) // 各阶段各有多少场（后端按全部比赛算，不随筛选变化）

// 点顶部统计块：只看这个阶段，回到第 1 页
function selectStat(stat) {
  if (activePhase.value === stat.key) return
  activePhase.value = stat.key
  go(1)
}

// 数据由后端按页返回，每次只取当前页
const { items, total: pagedTotal, page, loading, go } = usePagedList((paging) => {
  // 阶段是 '' 时不传这个参数，后端就返回全部
  return listCompetitions(false, paging, { phase: activePhase.value || undefined }).then((data) => {
    phaseCounts.value = data.phase_counts || {}
    return data
  })
}, PAGE_SIZE)

// 我所属队伍已关联的比赛 id（用于把“去组队申报”换成“已报名”）
const appliedCompIds = ref(new Set())

// 阶段标签配色（后端按时间现算返回）
const PHASE = {
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
  未发布: { type: 'info' },
}

const formatTime = (v) => (v ? v.replace('T', ' ').slice(0, 16) : '')

// 「全部比赛」的数量 = 四个阶段加起来
const totalOfAll = computed(() => Object.values(phaseCounts.value).reduce((sum, n) => sum + n, 0))

// 只有“报名中”的比赛能去建队申报；已报名过的显示“已报名”
const canApply = (c) => c.phase === '报名中' && !appliedCompIds.value.has(c.id)
const hasApplied = (c) => appliedCompIds.value.has(c.id)

function goCreate(comp) {
  router.push({ path: '/student/team/create', query: { comp_id: comp.id } })
}

function goDetail(comp) {
  router.push({ path: `/student/competitions/${comp.id}/application` })
}


async function fetchMyTeams() {
  try {
    const teams = await listMyTeams()
    appliedCompIds.value = new Set(teams.filter((t) => t.comp_id).map((t) => t.comp_id))
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

onMounted(() => {
  go(1)
  fetchMyTeams()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div class="header-text">
        <h2 class="page-title">比赛列表</h2>
        <p class="page-desc">已结束和未发布的比赛不会出现在这里；报名中的比赛可以点“去组队申报”</p>
      </div>
    </div>

    <!-- 顶部：按阶段统计。点一块 = 只看这个阶段的比赛 -->
    <div class="stat-row">
      <div
        v-for="stat in STATS"
        :key="stat.key"
        class="stat-card"
        :class="{ 'stat-card--active': activePhase === stat.key }"
        role="button"
        tabindex="0"
        @click="selectStat(stat)"
        @keydown.enter="selectStat(stat)"
      >
        <span class="stat-icon"><el-icon :size="18"><component :is="stat.icon" /></el-icon></span>
        <div>
          <div class="stat-num">{{ stat.key ? phaseCounts[stat.key] || 0 : totalOfAll }}</div>
          <div class="stat-label">{{ stat.label }}</div>
        </div>
      </div>
    </div>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && items.length === 0" :description="activePhase ? `暂时没有${activePhase}的比赛` : '暂无可参加的比赛'" />

      <div v-else class="comp-grid">
        <el-card
          v-for="c in items"
          :key="c.id"
          class="comp-card"
          shadow="hover"
        >
          <div class="comp-head">
            <h3 class="comp-name">{{ c.comp_name }}</h3>
            <el-tag :type="PHASE[c.phase]?.type || 'info'" class="phase-tag">{{ c.phase }}</el-tag>
          </div>
          <div class="comp-meta">
            <el-tag v-if="c.comp_type" size="small" effect="plain">{{ c.comp_type }}</el-tag>
            <span class="meta-item">
              每队队友上限 {{ c.max_members }} · 导师上限 {{ c.max_teachers }}
            </span>
            <span v-if="c.end_time" class="meta-item">申报截止：{{ formatTime(c.end_time) }}</span>
          </div>
          <p class="comp-desc">{{ c.comp_desc || '暂无简介' }}</p>
          <div class="comp-actions">
            <el-tag v-if="hasApplied(c)" type="success" effect="plain">已报名</el-tag>
            <el-button
              v-else-if="canApply(c)"
              type="primary"
              class="apply-btn"
              @click="goCreate(c)"
            >
              去组队申报
            </el-button>
            <el-tag v-else type="info" effect="plain">当前阶段不可报名</el-tag>
            <el-button link type="primary" class="detail-btn" @click="goDetail(c)">
              查看详情 →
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
.page-header {
  margin-bottom: 18px;
}

/* ---------- 顶部阶段筛选块 ---------- */
.stat-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;
  margin-bottom: 18px;
}

@media (max-width: 1100px) {
  .stat-row {
    grid-template-columns: repeat(3, 1fr);
  }
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  cursor: pointer;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.06);
  transition: transform 0.2s, box-shadow 0.2s;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgba(23, 37, 90, 0.1);
}

.stat-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  color: #6b7280;
  background: #f3f4f6;
  border-radius: 12px;
  flex-shrink: 0;
}

/* 选中的那一块用蓝色突出 */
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
  font-size: 22px;
  font-weight: 700;
  line-height: 1.1;
  color: #1f2937;
}

.stat-label {
  margin-top: 3px;
  font-size: 12px;
  color: #9ca3af;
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

.comp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

.comp-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
  transition: transform 0.2s;
}

.comp-card:hover {
  transform: translateY(-3px);
}

:deep(.el-card__body) {
  padding: 20px 22px;
}

.comp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.comp-name {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
  line-height: 1.4;
}

.phase-tag {
  flex-shrink: 0;
}

.comp-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 10px 0;
}

.meta-item {
  font-size: 12px;
  color: #6b7280;
}

.comp-desc {
  margin: 0 0 14px;
  font-size: 13px;
  line-height: 1.8;
  color: #6b7280;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.comp-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.detail-btn {
  padding-left: 0;
  padding-right: 0;
}

.apply-btn {
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  transition: opacity 0.2s;
}

.apply-btn:hover {
  opacity: 0.9;
}

/* 分页：居中，卡片下面留一点距离 */
.pagination {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}
</style>
