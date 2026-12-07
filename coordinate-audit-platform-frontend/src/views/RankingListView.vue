<script setup>
import { onMounted, ref } from 'vue'
import { usePagedList } from '@/composables/usePagination'
import { useRouter } from 'vue-router'
import { listFinishedCompetitions } from '@/api/competition'
import { getUser } from '@/utils/auth'

const router = useRouter()
// 每页 6 个卡片（一行 3 个，正好两行）
const PAGE_SIZE = 6
// 数据由后端按页返回，每次只取当前页
const { items, total: pagedTotal, page, loading, go } = usePagedList(listFinishedCompetitions, PAGE_SIZE)


// 学生和老师共用这个页面，按角色决定跳到哪个布局下的排名页
const rankingRoute = getUser().role === 'teacher' ? 'teacherRanking' : 'studentRanking'

const PHASE = {
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}
const fmt = (v) => (v ? String(v).replace('T', ' ').slice(0, 16) : '-')

function goRanking(comp) {
  router.push({ name: rankingRoute, params: { compId: comp.id } })
}


onMounted(() => go(1))
</script>

<template>
  <div>
    <div class="page-header">
      <h2 class="page-title">比赛排名</h2>
      <p class="page-desc">评审已经结束的比赛可以在这里查看排名；评审进行中的比赛排名不公开</p>
    </div>

    <div v-loading="loading" class="list-area">
      <el-empty v-if="!loading && items.length === 0" description="还没有结束评审的比赛" />

      <div v-else class="comp-grid">
        <div v-for="c in items" :key="c.id" class="comp-card">
          <div class="comp-head">
            <h3 class="comp-name">{{ c.comp_name }}</h3>
            <el-tag :type="PHASE[c.phase]?.type || 'info'" effect="light">{{ c.phase }}</el-tag>
          </div>
          <div class="comp-meta">
            <el-tag v-if="c.comp_type" size="small" effect="plain">{{ c.comp_type }}</el-tag>
            <span class="meta-item">评审截止：{{ fmt(c.review_end) }}</span>
          </div>
          <p class="comp-desc">{{ c.comp_desc || '暂无简介' }}</p>
          <div class="comp-actions">
            <span class="meta-item">最终分数为各评委总分的平均值</span>
            <el-button type="primary" class="rank-btn" round @click="goRanking(c)">查看排名</el-button>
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
  padding: 20px 22px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
  transition: transform 0.2s;
}

.comp-card:hover {
  transform: translateY(-3px);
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
  line-height: 1.4;
  color: #1f2937;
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
  display: -webkit-box;
  margin: 0 0 14px;
  overflow: hidden;
  font-size: 13px;
  line-height: 1.8;
  color: #6b7280;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.comp-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.rank-btn {
  padding-right: 20px;
  padding-left: 20px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

/* 分页：居中，卡片下面留一点距离 */
.pagination {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}
</style>
