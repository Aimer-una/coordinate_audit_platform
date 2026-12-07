<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Document, Download, Finished, Link } from '@element-plus/icons-vue'
import { getCompetitionReview, submitTeamScores } from '@/api/competition'
import { downloadEvidenceFile, downloadShenbaoDocument } from '@/api/application'

const route = useRoute()
const router = useRouter()
const compId = Number(route.params.compId)

const loading = ref(false)
const saving = ref(false)
const review = ref(null)
const activeTeamId = ref(null)
// 每支队伍的打分草稿：{ [teamId]: { [criterionId]: { score, comment } } }，切换队伍不会丢
const drafts = reactive({})

const PHASE = {
  未发布: { type: 'info' },
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}
const ROLE = { leader: '队长', member: '队友', teacher: '指导老师' }
const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }
const fmt = (v) => (v ? String(v).replace('T', ' ').slice(0, 16) : '未设置')

const teams = computed(() => review.value?.teams ?? [])
const activeTeam = computed(() => teams.value.find((t) => t.team_id === activeTeamId.value) || null)
const scoredCount = computed(() => teams.value.filter((t) => t.is_scored).length)
const sortedMembers = computed(() =>
  [...(activeTeam.value?.members ?? [])].sort((a, b) => (ROLE_ORDER[a.member_role] ?? 9) - (ROLE_ORDER[b.member_role] ?? 9)),
)

function draftOf(team) {
  // 第一次打开这支队伍时，用服务器上已有的分数初始化草稿
  if (!drafts[team.team_id]) {
    const entry = {}
    for (const c of team.criteria) entry[c.criterion_id] = { score: c.score, comment: c.comment || '' }
    drafts[team.team_id] = entry
  }
  return drafts[team.team_id]
}

// 切换到哪支队伍，就确保它有草稿（第一次打开时用服务器上已有的分数初始化）
watch(activeTeam, (team) => team && draftOf(team), { immediate: true })

// 当前队伍的草稿合计；没打全时返回 null
const draftTotal = computed(() => {
  const team = activeTeam.value
  if (!team) return null
  let sum = 0
  for (const c of team.criteria) {
    const value = draftOf(team)[c.criterion_id].score
    if (value === null || value === undefined) return null
    sum += Number(value)
  }
  return Math.round(sum * 100) / 100
})
const draftComplete = computed(() => draftTotal.value !== null)
// 草稿和已提交的分数不一样时，提示还没保存
const draftDirty = computed(() => {
  const team = activeTeam.value
  if (!team) return false
  return team.criteria.some((c) => {
    const d = draftOf(team)[c.criterion_id]
    return (d.score ?? null) !== (c.score ?? null) || (d.comment || '') !== (c.comment || '')
  })
})
const totalMax = computed(() =>
  Math.round((activeTeam.value?.criteria ?? []).reduce((sum, c) => sum + c.score_max, 0) * 100) / 100,
)

async function fetchReview() {
  loading.value = true
  try {
    const data = await getCompetitionReview(compId)
    review.value = data
    if (!activeTeamId.value && data.teams.length) activeTeamId.value = data.teams[0].team_id
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    loading.value = false
  }
}

async function handleSubmit() {
  const team = activeTeam.value
  if (!team) return
  if (!draftComplete.value) {
    ElMessage.warning('请为每一项指标打分')
    return
  }
  saving.value = true
  try {
    const draft = draftOf(team)
    const saved = await submitTeamScores(
      compId,
      team.team_id,
      team.criteria.map((c) => ({
        criterion_id: c.criterion_id,
        score: Number(draft[c.criterion_id].score),
        comment: draft[c.criterion_id].comment.trim() || null,
      })),
    )
    // 原地替换这支队伍，列表不会跳动
    const index = teams.value.findIndex((t) => t.team_id === saved.team_id)
    if (index !== -1) teams.value[index] = saved
    ElMessage.success(`「${saved.team_name}」评分已提交，合计 ${saved.total} 分`)
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    saving.value = false
  }
}

async function handleDownloadShenbao() {
  try {
    await downloadShenbaoDocument(activeTeam.value.team_id, activeTeam.value.shenbao?.file_name || '申报书')
  } catch (e) {
    ElMessage.error(e.message || '下载失败')
  }
}

async function handleDownloadEvidence(file) {
  try {
    await downloadEvidenceFile(activeTeam.value.team_id, file.attachment_id, file.file_name)
  } catch (e) {
    ElMessage.error(e.message || '下载失败')
  }
}

onMounted(fetchReview)
</script>

<template>
  <div v-loading="loading" class="page">
    <!-- 头部：返回 + 比赛信息 -->
    <div class="page-header">
      <el-button class="back-btn" link :icon="ArrowLeft" @click="router.push({ name: 'teacherJudging' })">
        返回我的评审
      </el-button>
      <div class="title-line">
        <h2 class="page-title">{{ review?.comp_name }}</h2>
        <el-tag :type="PHASE[review?.phase]?.type || 'info'" effect="light">{{ review?.phase }}</el-tag>
      </div>
      <p class="page-desc">
        评审时间 {{ fmt(review?.review_start) }} ~ {{ fmt(review?.review_end) }}
        <template v-if="!review?.review_start && !review?.review_end">（未设置，随时可评）</template>
        · 只评审通过了指导老师审核的队伍
      </p>
    </div>

    <div v-if="review?.lock_reason" class="lock-bar">
      <el-icon :size="15"><Finished /></el-icon>
      <span>{{ review.lock_reason }}，下面只能查看分数</span>
    </div>

    <div class="layout">
      <!-- 左侧：队伍列表 -->
      <aside class="side">
        <div class="side-head">
          <span class="side-title">参赛队伍</span>
          <span class="side-count">
            已评 <b>{{ scoredCount }}</b> / {{ teams.length }}
          </span>
        </div>
        <div class="side-progress">
          <div class="side-progress-bar" :style="{ width: `${teams.length ? (scoredCount / teams.length) * 100 : 0}%` }" />
        </div>
        <div class="team-list">
          <button
            v-for="t in teams"
            :key="t.team_id"
            type="button"
            class="team-item"
            :class="{ 'team-item--on': t.team_id === activeTeamId, 'team-item--done': t.is_scored }"
            @click="activeTeamId = t.team_id"
          >
            <span class="team-main">
              <span class="team-name">{{ t.team_name }}</span>
              <span class="team-members">
                {{ t.members.filter((m) => m.member_role !== 'teacher').map((m) => m.real_name).join('、') }}
              </span>
            </span>
            <span class="team-state">
              <el-tag v-if="t.is_scored" type="success" size="small" effect="light">{{ t.total }} 分</el-tag>
              <el-tag v-else type="info" size="small" effect="plain">未评</el-tag>
            </span>
          </button>
          <p v-if="review && !teams.length" class="side-empty">还没有通过审核的队伍</p>
        </div>
      </aside>

      <!-- 右侧：打分表 -->
      <section class="main">
        <div v-if="!activeTeam" class="main-empty">
          <span class="empty-icon"><el-icon :size="24"><Document /></el-icon></span>
          <p>这场比赛还没有可评审的队伍</p>
        </div>

        <template v-else>
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">{{ activeTeam.team_name }}</h3>
              <div class="member-tags">
                <el-tag
                  v-for="m in sortedMembers"
                  :key="m.user_id"
                  :type="m.member_role === 'teacher' ? 'warning' : 'primary'"
                  size="small"
                  effect="plain"
                >
                  {{ m.real_name }} · {{ ROLE[m.member_role] || m.member_role }}
                </el-tag>
              </div>
            </div>

            <div class="section-title">申报材料</div>
            <div class="files">
              <el-button
                v-if="activeTeam.shenbao"
                class="file-btn"
                :icon="Document"
                @click="handleDownloadShenbao"
              >
                {{ activeTeam.shenbao.file_name }}
              </el-button>
              <span v-else class="file-missing">未上传申报书</span>
              <el-button
                v-for="f in activeTeam.zuozheng"
                :key="f.attachment_id"
                class="file-btn file-btn--evidence"
                :icon="Link"
                @click="handleDownloadEvidence(f)"
              >
                {{ f.file_name }}
              </el-button>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3 class="card-title">评分</h3>
              <span v-if="activeTeam.is_scored" class="scored-hint">已于之前提交，可修改后重新提交</span>
            </div>

            <div class="crit-list">
              <div v-for="(c, i) in activeTeam.criteria" :key="c.criterion_id" class="crit-row">
                <div class="crit-line">
                  <span class="crit-index">{{ i + 1 }}</span>
                  <div class="crit-text">
                    <span class="crit-name">{{ c.criterion_name }}</span>
                    <span v-if="c.criterion_desc" class="crit-desc">{{ c.criterion_desc }}</span>
                  </div>
                  <div class="crit-score">
                    <el-input-number
                      v-model="draftOf(activeTeam)[c.criterion_id].score"
                      class="score-input"
                      :min="0"
                      :max="c.score_max"
                      :precision="2"
                      :step="1"
                      controls-position="right"
                      :disabled="!review?.can_score"
                      placeholder="打分"
                    />
                    <span class="score-max">/ {{ c.score_max }} 分</span>
                  </div>
                </div>
                <el-input
                  v-model="draftOf(activeTeam)[c.criterion_id].comment"
                  class="crit-comment"
                  type="textarea"
                  :autosize="{ minRows: 1, maxRows: 3 }"
                  maxlength="500"
                  placeholder="这一项的评语（选填）"
                  :disabled="!review?.can_score"
                />
              </div>
            </div>

            <div class="card-footer">
              <div class="total">
                <span class="total-label">本次评分合计</span>
                <span class="total-num" :class="{ 'total-num--empty': !draftComplete }">
                  {{ draftComplete ? draftTotal : '--' }}
                </span>
                <span class="total-unit">/ {{ totalMax }} 分</span>
                <span v-if="draftDirty && activeTeam.is_scored" class="total-dirty">有未保存的修改</span>
              </div>
              <el-button
                v-if="review?.can_score"
                class="submit-btn"
                type="primary"
                round
                :loading="saving"
                :disabled="!draftComplete"
                @click="handleSubmit"
              >
                {{ activeTeam.is_scored ? '修改评分' : '提交评分' }}
              </el-button>
            </div>
          </div>
        </template>
      </section>
    </div>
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

/* ---------- 锁定提示：还没开始 / 已截止 / 不是评委 ---------- */
.lock-bar {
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

/* ---------- 左右布局 ---------- */
.layout {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.side,
.card {
  border: none;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.side {
  position: sticky;
  top: 16px;
  padding: 18px 14px 14px;
}

.side-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.side-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
}

.side-count {
  font-size: 12px;
  color: #9ca3af;
}

.side-count b {
  font-size: 15px;
  color: #1d4ed8;
}

.side-progress {
  height: 5px;
  margin: 10px 0 12px;
  overflow: hidden;
  background: #f3f4f6;
  border-radius: 3px;
}

.side-progress-bar {
  height: 100%;
  background: linear-gradient(90deg, #1d4ed8, #4f46e5);
  border-radius: 3px;
  transition: width 0.3s;
}

.team-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: calc(100vh - 300px);
  overflow-y: auto;
}

.team-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  text-align: left;
  background: #f8fafc;
  border: 1px solid transparent;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.team-item:hover {
  background: #f5f7ff;
  border-color: #dbe0fe;
}

.team-item--on {
  background: #eef2ff;
  border-color: #1d4ed8;
}

.team-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.team-name {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.team-members {
  overflow: hidden;
  font-size: 12px;
  color: #9ca3af;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.team-state {
  flex-shrink: 0;
}

.side-empty {
  margin: 0;
  padding: 20px 0;
  font-size: 13px;
  color: #9ca3af;
  text-align: center;
}

/* ---------- 右侧 ---------- */
.main {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.main-empty {
  padding: 60px 0;
  text-align: center;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  margin: 0 auto 10px;
  color: #c7cdf5;
  background: #eef2ff;
  border-radius: 50%;
}

.main-empty p {
  margin: 0;
  font-size: 13px;
  color: #9ca3af;
}

.card {
  padding: 20px 22px;
}

.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.card-title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.scored-hint {
  margin-left: auto;
  font-size: 12px;
  color: #9ca3af;
}

.member-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.section-title {
  margin: 18px 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: #6b7280;
}

.files {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.file-btn {
  max-width: 100%;
  overflow: hidden;
}

.file-btn--evidence :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-missing {
  font-size: 13px;
  color: #c0c4cc;
}

/* ---------- 打分行 ---------- */
.crit-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 4px;
}

.crit-row {
  padding: 14px 14px 12px 16px;
  background: #f8fafc;
  border-radius: 14px;
}

.crit-line {
  display: flex;
  align-items: center;
  gap: 12px;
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

.crit-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.crit-name {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.crit-desc {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: #9ca3af;
}

.crit-score {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.score-input {
  width: 130px;
}

.score-max {
  font-size: 12px;
  color: #9ca3af;
  white-space: nowrap;
}

.crit-comment {
  margin-top: 8px;
}

.crit-comment :deep(.el-textarea__inner) {
  background: #fff;
  box-shadow: 0 0 0 1px #eef0f6 inset;
}

.crit-comment :deep(.el-textarea__inner:focus) {
  box-shadow: 0 0 0 1px #1d4ed8 inset;
}

/* ---------- 底部合计和提交 ---------- */
.card-footer {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 4px 0;
  margin-top: 14px;
  border-top: 1px solid #f1f3f9;
}

.total {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.total-label {
  font-size: 13px;
  color: #6b7280;
}

.total-num {
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
  color: #1d4ed8;
}

.total-num--empty {
  color: #c0c4cc;
}

.total-unit {
  font-size: 13px;
  color: #9ca3af;
}

.total-dirty {
  margin-left: 6px;
  font-size: 12px;
  color: #b45309;
}

.submit-btn {
  min-width: 130px;
  margin-left: auto;
  padding: 0 26px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

@media (max-width: 960px) {
  .layout {
    grid-template-columns: 1fr;
  }

  .side {
    position: static;
  }
}
</style>
