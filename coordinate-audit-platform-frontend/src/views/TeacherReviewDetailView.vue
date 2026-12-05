<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  CircleCheck,
  CircleClose,
  Clock,
  Collection,
  Document,
  Download,
  FolderOpened,
  InfoFilled,
  Remove,
  User,
} from '@element-plus/icons-vue'
import { approveApplication, getMemberDetail, getReviewDetail, rejectApplication } from '@/api/team'
import { downloadEvidenceFile, downloadShenbaoDocument } from '@/api/application'

const route = useRoute()
const router = useRouter()
const teamId = Number(route.params.teamId)

const loading = ref(false)
const acting = ref(false)
const team = ref(null)

// 通过/驳回各自的自定义弹窗
const approveDialogVisible = ref(false)
const rejectDialogVisible = ref(false)
const rejectReason = ref('')

// 成员信息弹窗：点成员行时拉取该成员的学号/学院/届/班级
const memberDialogVisible = ref(false)
const memberLoading = ref(false)
const memberDetail = ref(null)

const STATUS = {
  draft: { label: '草稿', type: 'info', icon: Collection },
  submitted: { label: '待审核', type: 'warning', icon: Clock },
  teacher_pass: { label: '已通过', type: 'success', icon: CircleCheck },
  teacher_reject: { label: '已驳回', type: 'danger', icon: CircleClose },
}

const STATUS_BANNER = {
  draft: {
    cls: 'banner--info',
    icon: InfoFilled,
    title: '队伍还在准备申报材料',
    desc: '学生尚未提交申报书，提交后这里会变成待审核状态。',
  },
  submitted: {
    cls: 'banner--warning',
    icon: Clock,
    title: '该队伍正在等待你的审核',
    desc: '请查看申报书与佐证材料后，选择通过或驳回（驳回需填写理由）。',
  },
  teacher_pass: {
    cls: 'banner--success',
    icon: CircleCheck,
    title: '申报已通过指导老师审核',
    desc: '该队伍的申报材料已确认，后续将进入平台评审流程。',
  },
  teacher_reject: {
    cls: 'banner--danger',
    icon: CircleClose,
    title: '申报已被驳回，等待学生修改',
    desc: '学生可按驳回理由修改后重新提交，届时会重新出现在你的待审核列表。',
  },
}

const ROLE_META = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }

const statusMeta = computed(() => STATUS[team.value?.apply_status] || STATUS.draft)
const banner = computed(() => STATUS_BANNER[team.value?.apply_status] || STATUS_BANNER.draft)
const students = computed(() =>
  [...(team.value?.members || [])]
    .filter((m) => m.member_role !== 'teacher')
    .sort((a, b) => (ROLE_ORDER[a.member_role] ?? 9) - (ROLE_ORDER[b.member_role] ?? 9)),
)
const teachers = computed(() => (team.value?.members || []).filter((m) => m.member_role === 'teacher'))

const shenbaoSize = computed(() => {
  const s = team.value?.shenbao
  if (!s) return ''
  return s.file_size >= 1024 * 1024
    ? `${(s.file_size / 1024 / 1024).toFixed(1)} MB`
    : `${Math.ceil(s.file_size / 1024)} KB`
})

// 版本历史分两组：带申报书的是“历次提交”，其余是学生移除佐证材料时产生的留档版本
const submissionVersions = computed(() =>
  (team.value?.versions || []).filter((v) => v.files.some((f) => f.tag === '申报书')),
)
const removedFiles = computed(() =>
  (team.value?.versions || [])
    .filter((v) => !v.files.some((f) => f.tag === '申报书'))
    .flatMap((v) => v.files.map((f) => ({ ...f, remark: v.remark }))),
)

const rejectReasonCount = computed(() => rejectReason.value.trim().length)

async function fetchDetail() {
  loading.value = true
  try {
    team.value = await getReviewDetail(teamId)
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    loading.value = false
  }
}

function goBack() {
  router.push('/teacher/review')
}

async function handleDownload() {
  try {
    await downloadShenbaoDocument(teamId, team.value?.shenbao?.file_name || '申报书')
  } catch (e) {
    ElMessage.error(e.message || '下载失败，请稍后重试')
  }
}

// 版本历史里任意附件（申报书/佐证材料）都用通用按附件下载接口
async function handleDownloadAttachment(file) {
  try {
    await downloadEvidenceFile(teamId, file.attachment_id, file.file_name)
  } catch (e) {
    ElMessage.error(e.message || '下载失败，请稍后重试')
  }
}

function formatSize(size) {
  if (size == null) return '-'
  return size >= 1024 * 1024 ? `${(size / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(size / 1024)} KB`
}

function formatTime(t) {
  return t ? String(t).replace('T', ' ').slice(0, 16) : '—'
}

async function openMemberDialog(m) {
  memberDialogVisible.value = true
  memberLoading.value = true
  memberDetail.value = null
  try {
    memberDetail.value = await getMemberDetail(teamId, m.user_id)
  } catch {
    // 错误提示已在拦截器里弹出；弹窗保持打开显示加载失败状态
  } finally {
    memberLoading.value = false
  }
}

async function confirmApprove() {
  acting.value = true
  try {
    team.value = await approveApplication(teamId)
    approveDialogVisible.value = false
    ElMessage.success('已通过该队伍的申报')
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    acting.value = false
  }
}

async function confirmReject() {
  if (!rejectReason.value.trim()) {
    ElMessage.warning('请填写驳回理由')
    return
  }
  acting.value = true
  try {
    team.value = await rejectApplication(teamId, rejectReason.value.trim())
    rejectDialogVisible.value = false
    ElMessage.success('已驳回该队伍的申报')
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    acting.value = false
  }
}

onMounted(fetchDetail)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-header">
      <div class="header-left">
        <el-button class="back-btn" :icon="ArrowLeft" circle @click="goBack" />
        <div class="header-text">
          <h2 class="page-title">{{ team?.team_name || '审核详情' }}</h2>
          <p class="page-desc" v-if="team">
            <el-icon class="desc-icon"><Collection /></el-icon>
            {{ team.comp_name }}
            <el-tag :type="statusMeta.type" size="small" effect="light" round class="status-tag">
              <el-icon class="tag-icon"><component :is="statusMeta.icon" /></el-icon>
              {{ statusMeta.label }}
            </el-tag>
          </p>
        </div>
      </div>
      <div v-if="team && team.apply_status === 'submitted'" class="actions">
        <el-button class="reject-btn" plain size="large" @click="rejectDialogVisible = true">
          <el-icon class="btn-icon"><CircleClose /></el-icon>
          驳回申报
        </el-button>
        <el-button class="approve-btn" size="large" @click="approveDialogVisible = true">
          <el-icon class="btn-icon"><CircleCheck /></el-icon>
          通过申报
        </el-button>
      </div>
    </div>

    <template v-if="team">
      <!-- 状态横幅：不同状态不同配色和文案 -->
      <div class="status-banner" :class="banner.cls">
        <el-icon class="banner-icon"><component :is="banner.icon" /></el-icon>
        <div class="banner-text">
          <div class="banner-title">{{ banner.title }}</div>
          <div class="banner-desc">{{ banner.desc }}</div>
        </div>
      </div>

      <div v-if="team.apply_status === 'teacher_reject' && team.reject_reason" class="reason-card">
        <div class="reason-head">
          <el-icon><CircleClose /></el-icon>
          <span>驳回理由</span>
        </div>
        <p class="reason-body">{{ team.reject_reason }}</p>
      </div>

      <div class="detail-grid">
        <el-card class="detail-card" shadow="never">
          <template #header>
            <div class="card-head">
              <span class="card-head-icon head-icon--member"><el-icon :size="15"><User /></el-icon></span>
              <span>队伍成员</span>
              <el-tag size="small" effect="plain" round class="count-tag">{{ students.length }} 名学生</el-tag>
            </div>
          </template>
          <div class="member-group-label">学生（{{ students.length }}）</div>
          <div class="member-list">
            <div
              v-for="m in students"
              :key="m.user_id"
              class="member-row member-row--clickable"
              title="点击查看详细信息"
              @click="openMemberDialog(m)"
            >
              <span class="member-avatar">{{ m.real_name.slice(0, 1) }}</span>
              <span class="member-name">{{ m.real_name }}</span>
              <el-tag :type="ROLE_META[m.member_role]?.type || 'info'" size="small" effect="light" round>
                {{ ROLE_META[m.member_role]?.label || m.member_role }}
              </el-tag>
            </div>
          </div>
          <template v-if="teachers.length">
            <el-divider class="member-divider" />
            <div class="member-group-label">指导老师（{{ teachers.length }}）</div>
            <div class="member-list">
              <div
                v-for="m in teachers"
                :key="m.user_id"
                class="member-row member-row--clickable"
                title="点击查看详细信息"
                @click="openMemberDialog(m)"
              >
                <span class="member-avatar avatar--teacher">{{ m.real_name.slice(0, 1) }}</span>
                <span class="member-name">{{ m.real_name }}</span>
                <el-tag type="success" size="small" effect="light" round>指导老师</el-tag>
              </div>
            </div>
          </template>
        </el-card>

        <el-card class="detail-card" shadow="never">
          <template #header>
            <div class="card-head">
              <span class="card-head-icon head-icon--doc"><el-icon :size="15"><Document /></el-icon></span>
              <span>申报书</span>
              <el-tag v-if="team.shenbao" size="small" effect="plain" round class="count-tag">
                {{ team.shenbao.version_no }}
              </el-tag>
            </div>
          </template>
          <template v-if="team.shenbao">
            <div class="shenbao-card">
              <div class="shenbao-file-icon">
                <el-icon :size="26"><Document /></el-icon>
              </div>
              <div class="shenbao-info">
                <div class="shenbao-name" :title="team.shenbao.file_name">{{ team.shenbao.file_name }}</div>
                <div class="shenbao-meta">
                  <span class="meta-chip">版本 {{ team.shenbao.version_no }}</span>
                  <span class="meta-chip">{{ shenbaoSize }}</span>
                </div>
              </div>
              <el-button class="download-btn" :icon="Download" @click="handleDownload">下载查看</el-button>
            </div>
            <div class="shenbao-tip">建议下载后仔细阅读申报内容，再决定通过或驳回。</div>
          </template>
          <el-empty v-else description="该队伍还没有上传申报书" :image-size="72" />
        </el-card>
      </div>

      <!-- 当前版本的佐证材料（学生提交申报时一并附上的，或在已提交后补充的） -->
      <el-card class="history-card" shadow="never">
        <template #header>
          <div class="card-head">
            <span class="card-head-icon head-icon--member"><el-icon :size="15"><FolderOpened /></el-icon></span>
            <span>佐证材料</span>
            <el-tag size="small" effect="plain" round class="count-tag">{{ team.zuozheng.length }} 份</el-tag>
          </div>
        </template>
        <div v-if="team.zuozheng.length" class="version-files">
          <div v-for="f in team.zuozheng" :key="f.attachment_id" class="version-file">
            <el-tag type="info" size="small" effect="plain">{{ f.file_type || '附件' }}</el-tag>
            <span class="vf-name" :title="f.file_name">{{ f.file_name }}</span>
            <span class="vf-size">{{ formatSize(f.file_size) }}</span>
            <span class="version-time">{{ formatTime(f.create_time) }}</span>
            <el-button link type="primary" size="small" :icon="Download" @click="handleDownloadAttachment(f)">
              下载
            </el-button>
          </div>
        </div>
        <el-empty v-else description="该队伍没有提交佐证材料" :image-size="72" />
      </el-card>

      <!-- 版本历史：申报是多版本的，驳回后重新提交，之前版本的材料仍可追溯 -->
      <el-card v-if="team.versions.length" class="history-card" shadow="never">
        <template #header>
          <div class="card-head">
            <span class="card-head-icon head-icon--doc"><el-icon :size="15"><Clock /></el-icon></span>
            <span>版本历史</span>
            <el-tag size="small" effect="plain" round class="count-tag">{{ team.versions.length }} 个版本</el-tag>
          </div>
        </template>
        <!-- 历次提交的版本：每个都带申报书，文件永不删除，被驳回的那一版也原样保留 -->
        <div v-for="v in submissionVersions" :key="v.version_id" class="version-block">
          <div class="version-head">
            <span class="version-chip" :class="{ 'version-chip--current': v.status === 'active' }">
              {{ v.version_no }}
            </span>
            <el-tag v-if="v.status === 'active'" type="primary" size="small" effect="light" round>当前版本</el-tag>
            <el-tag v-else type="info" size="small" effect="plain" round>已封存</el-tag>
            <span class="version-remark">{{ v.remark || '—' }}</span>
            <span class="version-time">{{ formatTime(v.create_time) }}</span>
          </div>
          <div v-if="v.files.length" class="version-files">
            <div v-for="f in v.files" :key="f.attachment_id" class="version-file">
              <el-tag :type="f.tag === '申报书' ? 'primary' : 'info'" size="small" effect="plain">
                {{ f.tag || '附件' }}
              </el-tag>
              <span class="vf-name" :title="f.file_name">{{ f.file_name }}</span>
              <span class="vf-size">{{ formatSize(f.file_size) }}</span>
              <el-button link type="primary" size="small" :icon="Download" @click="handleDownloadAttachment(f)">
                下载
              </el-button>
            </div>
          </div>
          <div v-else class="version-empty">该版本下暂无附件</div>
        </div>

        <!-- 学生从提交中移除的佐证材料：记录保留，单独归为一组 -->
        <template v-if="removedFiles.length">
          <div class="removed-title">
            <el-icon :size="14"><Remove /></el-icon>
            学生已移除的佐证材料（{{ removedFiles.length }} 份，仅作留档）
          </div>
          <div class="version-files version-files--removed">
            <div v-for="f in removedFiles" :key="f.attachment_id" class="version-file">
              <el-tag type="info" size="small" effect="plain">佐证材料</el-tag>
              <span class="vf-name" :title="f.file_name">{{ f.file_name }}</span>
              <span class="vf-size">{{ formatSize(f.file_size) }}</span>
              <span class="version-time">{{ f.remark }}</span>
              <el-button link type="primary" size="small" :icon="Download" @click="handleDownloadAttachment(f)">
                下载
              </el-button>
            </div>
          </div>
        </template>
      </el-card>
    </template>

    <!-- 成员信息弹窗 -->
    <el-dialog v-model="memberDialogVisible" title="成员信息" width="400px" class="review-dialog">
      <div v-loading="memberLoading" class="member-detail">
        <template v-if="memberDetail">
          <div class="md-head">
            <span
              class="member-avatar"
              :class="memberDetail.member_role === 'teacher' ? 'avatar--teacher' : ''"
            >
              {{ memberDetail.real_name.slice(0, 1) }}
            </span>
            <div class="md-head-text">
              <div class="md-name">{{ memberDetail.real_name }}</div>
              <el-tag
                :type="memberDetail.member_role === 'teacher' ? 'success' : 'primary'"
                size="small"
                effect="light"
                round
              >
                {{ memberDetail.member_role === 'teacher' ? '指导老师' : memberDetail.member_role === 'leader' ? '队长' : '队友' }}
              </el-tag>
            </div>
          </div>
          <div class="md-grid" :class="memberDetail.member_role === 'teacher' ? 'md-grid--teacher' : ''">
            <div class="md-item">
              <div class="md-label">学号 / 工号</div>
              <div class="md-value">{{ memberDetail.username }}</div>
            </div>
            <div class="md-item">
              <div class="md-label">学院</div>
              <div class="md-value">{{ memberDetail.academy || '未登记' }}</div>
            </div>
            <!-- 届/班级仅学生展示：老师没有这两个信息，显示“—”反而像信息缺失 -->
            <template v-if="memberDetail.member_role !== 'teacher'">
              <div class="md-item">
                <div class="md-label">届</div>
                <div class="md-value">{{ memberDetail.grade_year ? `${memberDetail.grade_year} 届` : '—' }}</div>
              </div>
              <div class="md-item">
                <div class="md-label">班级</div>
                <div class="md-value">{{ memberDetail.class_name || '—' }}</div>
              </div>
            </template>
            <!-- 联系方式：有就展示，没有不占位 -->
            <div v-if="memberDetail.phone" class="md-item">
              <div class="md-label">电话</div>
              <div class="md-value">{{ memberDetail.phone }}</div>
            </div>
            <div v-if="memberDetail.email" class="md-item">
              <div class="md-label">邮箱</div>
              <div class="md-value">{{ memberDetail.email }}</div>
            </div>
          </div>
        </template>
        <el-empty
          v-else-if="!memberLoading"
          description="未能获取成员信息"
          :image-size="64"
        />
      </div>
    </el-dialog>

    <!-- 通过申报弹窗：绿色成功风格 -->
    <el-dialog v-model="approveDialogVisible" width="440px" class="review-dialog" :show-close="false">
      <div class="dialog-body dialog-body--success">
        <span class="dialog-badge badge--success">
          <el-icon :size="30"><CircleCheck /></el-icon>
        </span>
        <h3 class="dialog-title">通过「{{ team?.team_name }}」的申报？</h3>
        <p class="dialog-desc">
          通过后队伍状态变为<strong>已通过</strong>，学生将不能再修改申报材料，
          该申报将进入后续流程。请确认已仔细查阅申报书。
        </p>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button class="footer-cancel" :disabled="acting" @click="approveDialogVisible = false">
            再想想
          </el-button>
          <el-button class="footer-confirm confirm--success" :loading="acting" @click="confirmApprove">
            确认通过
          </el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 驳回申报弹窗：红色警示风格 -->
    <el-dialog v-model="rejectDialogVisible" width="480px" class="review-dialog" :show-close="false">
      <div class="dialog-body dialog-body--danger">
        <span class="dialog-badge badge--danger">
          <el-icon :size="30"><CircleClose /></el-icon>
        </span>
        <h3 class="dialog-title">驳回「{{ team?.team_name }}」的申报</h3>
        <p class="dialog-desc">
          驳回后队伍状态变为<strong>已驳回</strong>，学生需按你填写的理由修改申报书后重新提交。
          驳回理由会展示给学生，请写得具体一些。
        </p>
        <el-input
          v-model="rejectReason"
          type="textarea"
          :rows="4"
          maxlength="500"
          show-word-limit
          placeholder="例如：申报书第二部分研究内容与比赛主题不符，请修改后重新提交…"
          class="reject-input"
        />
        <div class="reject-hint" :class="{ 'reject-hint--ok': rejectReasonCount > 0 }">
          {{ rejectReasonCount > 0 ? `已填写 ${rejectReasonCount} 字，提交后学生会立即看到` : '驳回理由必填，不能为空' }}
        </div>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button class="footer-cancel" :disabled="acting" @click="rejectDialogVisible = false">
            取消
          </el-button>
          <el-button class="footer-confirm confirm--danger" :loading="acting" @click="confirmReject">
            确认驳回
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.back-btn {
  flex-shrink: 0;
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
  color: #6b7280;
  display: flex;
  align-items: center;
  gap: 6px;
}

.desc-icon {
  color: #4f46e5;
}

.status-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.tag-icon {
  font-size: 12px;
}

.actions {
  display: flex;
  gap: 12px;
  flex-shrink: 0;
}

.reject-btn {
  --el-button-text-color: #dc2626;
  --el-button-border-color: #fca5a5;
  --el-button-hover-bg-color: #fef2f2;
  --el-button-hover-border-color: #ef4444;
}

.approve-btn {
  --el-button-bg-color: #059669;
  --el-button-border-color: #059669;
  --el-button-hover-bg-color: #1d4ed8;
  --el-button-hover-border-color: #1d4ed8;
}

.btn-icon {
  margin-right: 6px;
}

/* 状态横幅 */
.status-banner {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 16px 20px;
  border-radius: 14px;
  margin-bottom: 16px;
  border: 1px solid transparent;
}

.banner--info {
  background: #eff6ff;
  border-color: #bfdbfe;
  color: #1d4ed8;
}

.banner--warning {
  background: #fffbeb;
  border-color: #fde68a;
  color: #b45309;
}

.banner--success {
  background: #f0fdf4;
  border-color: #bbf7d0;
  color: #15803d;
}

.banner--danger {
  background: #fef2f2;
  border-color: #fecaca;
  color: #b91c1c;
}

.banner-icon {
  font-size: 22px;
  margin-top: 2px;
}

.banner-title {
  font-size: 15px;
  font-weight: 700;
  color: inherit;
}

.banner-desc {
  margin-top: 4px;
  font-size: 13px;
  color: #4b5563;
}

/* 驳回理由卡片 */
.reason-card {
  padding: 16px 20px;
  border-radius: 14px;
  background: #fff;
  border: 1px solid #fecaca;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
  margin-bottom: 16px;
}

.reason-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  color: #b91c1c;
}

.reason-body {
  margin: 10px 0 0;
  font-size: 14px;
  line-height: 1.7;
  color: #374151;
  white-space: pre-wrap;
}

/* 详情卡片 */
.detail-grid {
  display: grid;
  grid-template-columns: 5fr 6fr;
  gap: 16px;
}

.detail-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

:deep(.el-card__header) {
  padding: 16px 20px;
  border-bottom: 1px solid #f1f5f9;
}

.card-head {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
  font-weight: 700;
  color: #1f2937;
}

.card-head-icon {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  color: #fff;
}

.head-icon--member {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.head-icon--doc {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.count-tag {
  margin-left: auto;
}

.member-group-label {
  font-size: 12px;
  font-weight: 600;
  color: #9ca3af;
  letter-spacing: 1px;
  margin-bottom: 8px;
}

.member-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.member-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 9px 12px;
  background: #f8fafc;
  border-radius: 10px;
}

.member-row--clickable {
  cursor: pointer;
  transition: all 0.15s;
}

.member-row--clickable:hover {
  background: #eef2ff;
  transform: translateX(2px);
}

/* 成员信息弹窗 */
.member-detail {
  min-height: 120px;
}

.md-head {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
}

.md-head-text {
  display: flex;
  align-items: center;
  gap: 10px;
}

.md-name {
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.md-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

/* 老师只有两项，单行占满更舒展 */
.md-grid--teacher {
  grid-template-columns: 1fr;
}

.md-item {
  padding: 10px 14px;
  background: #f8fafc;
  border-radius: 10px;
}

.md-label {
  font-size: 12px;
  color: #9ca3af;
}

.md-value {
  margin-top: 4px;
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
  word-break: break-all;
}

.member-avatar {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  font-size: 13px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  flex-shrink: 0;
}

.avatar--teacher {
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.member-name {
  flex: 1;
  font-size: 14px;
  color: #374151;
}

.member-divider {
  margin: 16px 0;
}

/* 申报书卡片 */
.shenbao-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px;
  border: 1px dashed #c7d2fe;
  background: #eef2ff;
  border-radius: 14px;
}

.shenbao-file-icon {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 12px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  flex-shrink: 0;
}

.shenbao-info {
  flex: 1;
  min-width: 0;
}

.shenbao-name {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
  word-break: break-all;
}

.shenbao-meta {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.meta-chip {
  padding: 2px 10px;
  border-radius: 999px;
  background: #dbe0fe;
  color: #3730a3;
  font-size: 12px;
}

.download-btn {
  --el-button-bg-color: #059669;
  --el-button-border-color: #059669;
  --el-button-hover-bg-color: #1d4ed8;
  --el-button-hover-border-color: #1d4ed8;
  flex-shrink: 0;
}

.shenbao-tip {
  margin-top: 12px;
  font-size: 12px;
  color: #9ca3af;
  text-align: center;
}

/* 版本历史 */
.history-card {
  margin-top: 16px;
  border: none;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.version-block {
  padding: 14px 16px;
  background: #f8fafc;
  border-radius: 12px;
}

.version-block + .version-block {
  margin-top: 12px;
}

.version-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.version-chip {
  padding: 2px 12px;
  border-radius: 999px;
  background: #94a3b8;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}

.version-chip--current {
  background: #1d4ed8;
}

.version-remark {
  flex: 1;
  font-size: 13px;
  color: #6b7280;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.version-time {
  font-size: 12px;
  color: #9ca3af;
  flex-shrink: 0;
}

.version-files {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.version-file {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  background: #fff;
  border-radius: 8px;
}

.vf-name {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: #374151;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.vf-size {
  font-size: 12px;
  color: #9ca3af;
  flex-shrink: 0;
}

.version-empty {
  margin-top: 10px;
  font-size: 12px;
  color: #9ca3af;
}

.removed-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 18px 0 8px;
  font-size: 12px;
  font-weight: 600;
  color: #9ca3af;
}

.version-files--removed {
  margin-top: 0;
  padding: 10px 12px;
  background: #f8fafc;
  border-radius: 12px;
}

/* 审核弹窗 */
.dialog-body {
  text-align: center;
  padding: 8px 6px 0;
}

.dialog-badge {
  display: inline-grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  margin-bottom: 16px;
}

.badge--success {
  color: #059669;
  background: #d1fae5;
}

.badge--danger {
  color: #dc2626;
  background: #fee2e2;
}

.dialog-title {
  margin: 0 0 10px;
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.dialog-desc {
  margin: 0 auto 16px;
  max-width: 340px;
  font-size: 13px;
  line-height: 1.8;
  color: #6b7280;
}

.dialog-desc strong {
  color: #374151;
}

.dialog-body--danger .dialog-desc {
  max-width: 380px;
  text-align: left;
}

.reject-input {
  text-align: left;
}

.reject-hint {
  margin-top: 8px;
  font-size: 12px;
  color: #9ca3af;
  text-align: left;
}

.reject-hint--ok {
  color: #059669;
}

.dialog-footer {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding-bottom: 4px;
}

.footer-cancel,
.footer-confirm {
  min-width: 120px;
  border-radius: 10px;
}

.confirm--success {
  --el-button-bg-color: #059669;
  --el-button-border-color: #059669;
  --el-button-hover-bg-color: #1d4ed8;
  --el-button-hover-border-color: #1d4ed8;
}

.confirm--danger {
  --el-button-bg-color: #dc2626;
  --el-button-border-color: #dc2626;
  --el-button-hover-bg-color: #b91c1c;
  --el-button-hover-border-color: #b91c1c;
}

@media (max-width: 900px) {
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>

<style>
/* 弹窗圆角（非 scoped，作用于 dialog 本体） */
.review-dialog {
  border-radius: 16px;
}
</style>
