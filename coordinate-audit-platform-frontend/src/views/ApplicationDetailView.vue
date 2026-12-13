<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Close, InfoFilled, Lock, UploadFilled, Warning } from '@element-plus/icons-vue'
import {
  downloadEvidenceFile,
  downloadShenbaoDocument,
  getApplication,
  submitApplication,
} from '@/api/application'

const route = useRoute()
const router = useRouter()
const compId = Number(route.params.compId)

const loading = ref(false)
const view = ref(null) // 后端聚合视图：comp + team + shenbao + zuozheng（已落库的当前版本）
const uploading = ref(false)
const downloadingId = ref(null)

// ---- 本地编辑状态：只存在浏览器里，点提交才落库 ----
const pickedShenbao = ref(null) // 新选的申报书文件（替换当前的）
const shenbaoRemoved = ref(false) // 是否在本地移除了当前申报书
const removedEvidenceIds = ref([]) // 本地移除的现有佐证材料 attachment_id
const pendingEvidence = ref([]) // 本地新增的佐证材料文件

const isLeader = computed(() => view.value?.team?.my_role === 'leader')
const applyStatus = computed(() => view.value?.team?.apply_status ?? null)
const phaseEditable = computed(() => view.value?.comp_phase === '报名中')
// 可编辑：队长 + 报名期内 + 未在审核中（草稿 / 被驳回）。已提交状态下只能查看，要改等老师驳回
const canEdit = computed(
  () => isLeader.value && phaseEditable.value && ['draft', 'teacher_reject'].includes(applyStatus.value),
)
const isRejected = computed(() => applyStatus.value === 'teacher_reject')

// 建队时队伍里只有队长，队友和老师同意邀请后才加入；各至少 1 人才能提交申报
const teamFull = computed(() => {
  const members = view.value?.team?.members ?? []
  return members.some((m) => m.member_role === 'member') && members.some((m) => m.member_role === 'teacher')
})

// 页面展示用的申报书：本地移除后就不显示（数据库里还在，提交时才真正不带它）
const shownShenbao = computed(() => (shenbaoRemoved.value ? null : (view.value?.shenbao ?? null)))
// 页面展示用的佐证材料：去掉本地移除的
const shownZuozheng = computed(() =>
  (view.value?.zuozheng ?? []).filter((a) => !removedEvidenceIds.value.includes(a.attachment_id)),
)
// 提交后新版本里实际会有的佐证材料份数（用于提交前预览）
const resultEvidenceCount = computed(() => shownZuozheng.value.length + pendingEvidence.value.length)
// 有没有未提交的修改（用于离开提示和提交按钮禁用）
const hasChanges = computed(
  () =>
    shenbaoRemoved.value ||
    removedEvidenceIds.value.length > 0 ||
    pendingEvidence.value.length > 0 ||
    pickedShenbao.value !== null,
)
// 没有可提交的申报书：当前申报书被移除/不存在，且没选新文件
const missingShenbao = computed(() => !pickedShenbao.value && !shownShenbao.value)

const ROLE = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
// 与后端 apply_team.apply_status 状态机保持一致，缺一个状态就会错误显示成未创建
const APPLY_STATUS = {
  draft: { label: '草稿（未提交）', type: 'info' },
  submitted: { label: '已提交申报，等待指导老师审核', type: 'warning' },
  teacher_pass: { label: '指导老师已通过', type: 'success' },
  teacher_reject: { label: '被指导老师驳回，请修改后重新提交', type: 'danger' },
}

const formatSize = (size) => {
  if (size == null) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(2)} MB`
}
const formatTime = (v) => (v ? v.replace('T', ' ').slice(0, 19) : '')

// 每次重新拉取后端数据后，清空本地编辑状态
function resetLocalEdits() {
  pickedShenbao.value = null
  shenbaoRemoved.value = false
  removedEvidenceIds.value = []
  pendingEvidence.value = []
}

async function fetchView() {
  loading.value = true
  try {
    view.value = await getApplication(compId)
    resetLocalEdits()
  } catch {
    // 错误提示已在拦截器里弹出（如比赛不存在）
  } finally {
    loading.value = false
  }
}

function onShenbaoChange(file) {
  pickedShenbao.value = file.raw
  // 选了新文件就等于不再处于「已移除」状态
  shenbaoRemoved.value = false
}

// 本地移除当前申报书（不调接口）
function removeShenbao() {
  shenbaoRemoved.value = true
  pickedShenbao.value = null
}

// 撤销本地移除申报书
function restoreShenbao() {
  shenbaoRemoved.value = false
  pickedShenbao.value = null
}

// 选了新文件后想换一个：清掉当前选择，上传区会重新出现
function pickShenbaoAgain() {
  pickedShenbao.value = null
}

// 佐证材料：选择即加入本地待提交列表
function onEvidenceChange(file) {
  const dup = pendingEvidence.value.some((f) => f.name === file.name)
  if (dup) {
    ElMessage.warning(`文件 ${file.name} 已在待提交列表中`)
    return
  }
  pendingEvidence.value.push(file.raw)
}

// 本地移除一份已有的佐证材料（不调接口）
function removeEvidence(att) {
  if (!removedEvidenceIds.value.includes(att.attachment_id)) {
    removedEvidenceIds.value.push(att.attachment_id)
  }
}

// 把本地新增的某个文件从待提交列表拿掉
function removePending(index) {
  pendingEvidence.value.splice(index, 1)
}

// 统一提交：把本地所有编辑一次发给后端，由后端生成新版本。状态 → submitted
async function handleSubmitApplication() {
  if (missingShenbao.value) {
    ElMessage.warning('申报书是必传的，请先选择申报书文件')
    return
  }
  // 只有一次点击“提交”才会真正落库，所以先把最终内容列给用户确认
  try {
    await confirmSubmit()
  } catch {
    return
  }
  uploading.value = true
  try {
    // keep_ids：当前版本里要保留的佐证材料 id（去掉本地移除的）。一份都不留时是空数组
    const keepIds = shownZuozheng.value.map((a) => a.attachment_id)
    view.value = await submitApplication(
      view.value.team.id,
      pickedShenbao.value || null,
      pendingEvidence.value,
      keepIds,
    )
    resetLocalEdits()
    ElMessage.success('申报已提交，等待指导老师审核')
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    uploading.value = false
  }
}

async function handleShenbaoDownload() {
  downloadingId.value = 'shenbao'
  try {
    await downloadShenbaoDocument(view.value.team.id, '申报书')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    downloadingId.value = null
  }
}

async function handleDownload(att) {
  downloadingId.value = att.attachment_id
  try {
    await downloadEvidenceFile(view.value.team.id, att.attachment_id, att.file_name)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    downloadingId.value = null
  }
}

// ---------- 提交确认：把这次提交的内容列清楚，用户确认后才真正提交 ----------
const submitVisible = ref(false)

// 这次提交的内容：申报书是换新的还是沿用，佐证材料保留几份、新增几份
const submitRows = computed(() => [
  { label: '申报书', value: pickedShenbao.value ? '更换为新文件' : '沿用当前文件', changed: Boolean(pickedShenbao.value) },
  {
    label: '佐证材料',
    value: pendingEvidence.value.length
      ? `保留现有 ${shownZuozheng.value.length} 份，新增 ${pendingEvidence.value.length} 份`
      : `保留现有 ${shownZuozheng.value.length} 份`,
    changed: Boolean(pendingEvidence.value.length),
  },
])

// 返回一个 Promise：点「提交」时 resolve，关掉弹窗（再检查一下 / × / Esc / 遮罩）时 reject
function confirmSubmit() {
  submitVisible.value = true
  return new Promise((resolve, reject) => {
    settleSubmit = { resolve, reject }
  })
}

let settleSubmit = null

watch(submitVisible, (visible) => {
  if (!visible && settleSubmit) {
    settleSubmit.reject()
    settleSubmit = null
  }
})

function acceptSubmit() {
  const settle = settleSubmit
  submitVisible.value = false
  if (settle) {
    settle.resolve()
    settleSubmit = null
  }
}

// ---------- 离开提示：有未提交的修改时，离开页面前弹窗确认 ----------
const leaveVisible = ref(false)
let settleLeave = null // 路由在等这个弹窗的结果：resolve(true) 放行，resolve(false) 留在本页

// 有未提交的修改时，离开页面（站内跳转）前提醒。返回一个 Promise，等用户在弹窗里选
onBeforeRouteLeave(() => {
  if (!hasChanges.value) return true
  leaveVisible.value = true
  return new Promise((resolve) => {
    settleLeave = resolve
  })
})

// 弹窗怎么关掉的都算「留在此页」：右上角的 ×、Esc、点遮罩，以及按钮
watch(leaveVisible, (visible) => {
  if (!visible && settleLeave) {
    settleLeave(false)
    settleLeave = null
  }
})

function leavePage() {
  leaveVisible.value = false // 上面的 watch 会把结果告诉路由；这里直接放行，不等动画
  if (settleLeave) {
    settleLeave(true)
    settleLeave = null
  }
}

function beforeUnload(e) {
  if (!hasChanges.value) return
  e.preventDefault()
  e.returnValue = ''
}

onMounted(() => {
  fetchView()
  window.addEventListener('beforeunload', beforeUnload)
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnload)
})
</script>

<template>
  <div class="page" v-loading="loading">
    <el-empty v-if="!loading && !view" description="比赛不存在或已结束" />

    <template v-else-if="!loading && view">
      <!-- 比赛信息 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h2 class="page-title">{{ view.comp_name }}</h2>
            <div class="comp-meta">
              <el-tag :type="view.comp_phase === '报名中' ? 'success' : 'info'" size="small">
                {{ view.comp_phase }}
              </el-tag>
            </div>
          </div>
          <el-button link @click="router.push('/student/competitions')">← 返回比赛列表</el-button>
        </div>
      </el-card>

      <!-- 我的队伍 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h3 class="section-title">我的队伍</h3>
          </div>
          <el-tag :type="APPLY_STATUS[applyStatus]?.type || 'info'">
            申报状态：{{ APPLY_STATUS[applyStatus]?.label || '未创建' }}
          </el-tag>
        </div>

        <el-empty v-if="!view.team" description="你还没有该比赛的队伍">
          <el-button
            v-if="view.comp_phase === '报名中'"
            type="primary"
            @click="router.push({ path: '/student/team/create', query: { comp_id: compId } })"
          >
            去创建队伍
          </el-button>
        </el-empty>

        <div v-else class="members">
          <div v-for="m in view.team.members" :key="m.user_id" class="member">
            <span class="member-name">{{ m.real_name }}</span>
            <el-tag :type="ROLE[m.member_role]?.type || 'info'" size="small" effect="plain">
              {{ ROLE[m.member_role]?.label || m.member_role }}
            </el-tag>
            <span v-if="m.user_id === view.team.my_user_id" class="me-hint">（我）</span>
          </div>
        </div>

        <!-- 被驳回时把老师的理由亮出来，学生才知道要改什么 -->
        <el-alert
          v-if="view.team?.apply_status === 'teacher_reject'"
          class="reject-alert"
          type="error"
          :closable="false"
          show-icon
        >
          <template #title>申报被驳回</template>
          <div class="reject-reason">
            指导老师的驳回理由：{{ view.team.reject_reason || '（未填写理由）' }}
          </div>
          <div class="reject-tip">
            只改申报书：在下方选新文件即可；只改佐证材料：直接增删。改完点「重新提交」。
          </div>
        </el-alert>
      </el-card>

      <!-- 申报书：移除 / 更换都只是本地操作，点「提交申报」才落库 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h3 class="section-title">申报书</h3>
            <p v-if="canEdit" class="section-sub">必传。更换或移除后，点下方「提交申报」才会生效</p>
          </div>
        </div>

        <!-- 三种状态互斥：选了新文件 → 只显示新文件；否则有旧文件 → 显示旧文件；被移除 → 提示 -->
        <div v-if="pickedShenbao" class="file-row file-row--pending">
          <el-icon class="file-icon"><UploadFilled /></el-icon>
          <div class="file-info">
            <div class="file-name">{{ pickedShenbao.name }}</div>
            <div class="file-meta">{{ formatSize(pickedShenbao.size) }} · 新申报书，提交后生效</div>
          </div>
          <div class="file-actions">
            <el-button link type="primary" @click="pickShenbaoAgain">重新选择</el-button>
            <el-button v-if="view.shenbao" link @click="restoreShenbao">恢复原文件</el-button>
            <el-button v-else link type="danger" @click="pickedShenbao = null">取消选择</el-button>
          </div>
        </div>

        <div v-else-if="shownShenbao" class="file-row">
          <el-icon class="file-icon"><Lock /></el-icon>
          <div class="file-info">
            <div class="file-name">{{ shownShenbao.file_name }}</div>
            <div class="file-meta">
              {{ formatSize(shownShenbao.file_size) }} · 版本 {{ shownShenbao.version_no }} ·
              上传时间 {{ formatTime(shownShenbao.create_time) }}
            </div>
          </div>
          <div class="file-actions">
            <el-button :loading="downloadingId === 'shenbao'" @click="handleShenbaoDownload">
              下载到本地
            </el-button>
            <el-button v-if="canEdit" type="danger" plain @click="removeShenbao">移除</el-button>
          </div>
        </div>

        <!-- 申报书被本地移除：提示并给撤销入口 -->
        <el-alert
          v-else-if="shenbaoRemoved && view.shenbao"
          class="local-alert"
          type="warning"
          :closable="false"
          show-icon
        >
          <template #title>申报书已移除（尚未提交）</template>
          <div class="local-alert-body">
            可以在下方选择新的申报书；
            <el-button link type="primary" size="small" @click="restoreShenbao">撤销移除</el-button>
          </div>
        </el-alert>

        <!-- 可编辑且当前没有选中的新文件：选申报书（首次提交必选；被驳回时不换就不用选） -->
        <el-upload
          v-if="canEdit && !pickedShenbao"
          drag
          class="upload-area"
          :auto-upload="false"
          :show-file-list="false"
          :on-change="onShenbaoChange"
          accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">
            {{ shownShenbao ? '更换申报书：拖拽新文件到这里，或点击选择（不换就不用选）' : '申报书（必传）：拖拽文件到这里，或点击选择' }}
          </div>
          <div class="upload-hint">仅支持 pdf / doc / docx / jpg / png，不超过 20MB</div>
        </el-upload>

        <!-- 不可编辑：没有任何申报书时的说明 -->
        <div v-if="!canEdit && !shownShenbao" class="leader-hint">
          {{ isLeader ? '当前状态不可提交申报材料' : '队长尚未上传申报书，队员可在上传后下载查看' }}
        </div>

        <div v-if="!phaseEditable" class="phase-hint">
          该比赛已过申报期，申报材料不可上传或修改
        </div>
      </el-card>

      <!-- 佐证材料：移除 / 新增都只是本地操作，点「提交申报」才落库 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h3 class="section-title">佐证材料</h3>
            <p class="section-sub">
              <template v-if="canEdit">
                选填。增删后点下方「提交申报」才会生效，老师看到的仍是上一次提交的内容
              </template>
              <template v-else>选填。当前状态不可修改{{ applyStatus === 'submitted' ? '，如需调整请等待指导老师驳回后再修改' : '' }}</template>
            </p>
          </div>
        </div>

        <!-- 已有的佐证材料（去掉本地移除的） -->
        <el-empty
          v-if="shownZuozheng.length === 0 && pendingEvidence.length === 0"
          description="还没有佐证材料"
          :image-size="72"
        />
        <div v-else class="evidence-list">
          <div v-for="att in shownZuozheng" :key="att.attachment_id" class="file-row">
            <div class="file-info">
              <div class="file-name">{{ att.file_name }}</div>
              <div class="file-meta">
                {{ formatSize(att.file_size) }} · {{ att.file_type }} ·
                上传时间 {{ formatTime(att.create_time) }}
              </div>
            </div>
            <div class="file-actions">
              <el-button
                size="small"
                :loading="downloadingId === att.attachment_id"
                @click="handleDownload(att)"
              >
                下载
              </el-button>
              <el-button v-if="canEdit" size="small" type="danger" plain @click="removeEvidence(att)">
                移除
              </el-button>
            </div>
          </div>

          <!-- 本地新增、尚未提交的佐证材料 -->
          <div v-for="(f, i) in pendingEvidence" :key="f.name + i" class="file-row file-row--pending">
            <el-icon class="file-icon"><UploadFilled /></el-icon>
            <div class="file-info">
              <div class="file-name">{{ f.name }}</div>
              <div class="file-meta">{{ formatSize(f.size) }} · 新文件，提交后生效</div>
            </div>
            <div class="file-actions">
              <el-button size="small" link type="danger" @click="removePending(i)">取消选择</el-button>
            </div>
          </div>
        </div>

        <!-- 本地移除记录：可撤销 -->
        <div v-if="removedEvidenceIds.length" class="removed-bar">
          已移除 {{ removedEvidenceIds.length }} 份佐证材料（尚未提交）
          <el-button link type="primary" size="small" @click="removedEvidenceIds = []">全部撤销</el-button>
        </div>

        <!-- 可编辑时：添加佐证材料 -->
        <el-upload
          v-if="canEdit"
          class="evidence-upload"
          drag
          multiple
          :auto-upload="false"
          :show-file-list="false"
          :on-change="onEvidenceChange"
          accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">添加佐证材料：拖拽文件到这里，或点击选择（可多个）</div>
          <div class="upload-hint">仅支持 pdf / doc / docx / jpg / png，单个不超过 20MB</div>
        </el-upload>

        <div v-if="!isLeader && shownZuozheng.length" class="member-hint">佐证材料由队长上传管理，队员可下载查看</div>
      </el-card>

      <!-- 统一提交栏：只在可编辑状态显示；所有本地编辑在这里一次提交 -->
      <!-- 队友/老师还没同意加入：不能提交，引导去队伍详情页看邀请进度 -->
      <el-alert
        v-if="canEdit && !teamFull"
        class="team-alert"
        type="warning"
        :closable="false"
        show-icon
      >
        <template #title>队伍成员还没齐，暂时不能提交申报</template>
        <div class="team-alert-body">
          提交申报前至少需要 1 名队友和 1 名指导老师同意加入。
          <el-button
            link
            type="primary"
            size="small"
            @click="router.push({ name: 'teamDetail', params: { teamId: view.team.id } })"
          >
            查看邀请进度
          </el-button>
        </div>
      </el-alert>

      <div v-if="canEdit" class="submit-bar">
        <div class="submit-summary">
          <div class="submit-title">{{ isRejected ? '重新提交申报' : '提交申报' }}</div>
          <div class="submit-desc">
            申报书：{{
              pickedShenbao
                ? `${pickedShenbao.name}（替换当前）`
                : shownShenbao
                  ? `${shownShenbao.file_name}（沿用）`
                  : '尚未选择（必传）'
            }}
            · 佐证材料：{{ resultEvidenceCount }} 份<template v-if="removedEvidenceIds.length">（已移除 {{ removedEvidenceIds.length }} 份）</template><template v-if="pendingEvidence.length">（新增 {{ pendingEvidence.length }} 份）</template>
          </div>
        </div>
        <el-button
          type="primary"
          size="large"
          :loading="uploading"
          :disabled="missingShenbao || !teamFull"
          @click="handleSubmitApplication"
        >
          {{ isRejected ? '重新提交' : '提交申报' }}
        </el-button>
      </div>
    </template>
    <!-- 提交确认：把这次提交的内容列出来，确认后才提交 -->
    <el-dialog
      v-model="submitVisible"
      class="submit-dialog"
      width="460px"
      :show-close="false"
      align-center
    >
      <template #header>
        <div class="leave-head">
          <span class="submit-badge"><el-icon :size="22"><UploadFilled /></el-icon></span>
          <div class="leave-head-text">
            <div class="leave-title">{{ isRejected ? '重新提交申报' : '提交申报' }}</div>
            <p class="leave-sub">提交后由指导老师审核</p>
          </div>
          <button class="leave-close" type="button" aria-label="再检查一下" @click="submitVisible = false">
            <el-icon :size="16"><Close /></el-icon>
          </button>
        </div>
      </template>

      <div class="submit-body">
        <div class="submit-row" v-for="row in submitRows" :key="row.label">
          <span class="submit-label">{{ row.label }}</span>
          <span class="submit-value">{{ row.value }}</span>
          <span v-if="row.changed" class="submit-changed">有改动</span>
        </div>
        <div class="submit-tip">
          <el-icon :size="15"><InfoFilled /></el-icon>
          提交后会生成新的版本，队伍申报状态变为「已提交」
        </div>
      </div>

      <template #footer>
        <button class="leave-btn submit-cancel" type="button" @click="submitVisible = false">再检查一下</button>
        <button class="leave-btn leave-stay" type="button" @click="acceptSubmit">
          {{ isRejected ? '重新提交' : '提交申报' }}
        </button>
      </template>
    </el-dialog>

    <!-- 离开提示：不用默认的确认框，做成和其它弹窗一致的样子 -->
    <el-dialog
      v-model="leaveVisible"
      class="leave-dialog"
      width="440px"
      :show-close="false"
      align-center
    >
      <template #header>
        <div class="leave-head">
          <span class="leave-badge"><el-icon :size="22"><Warning /></el-icon></span>
          <div class="leave-head-text">
            <div class="leave-title">有修改还没提交</div>
            <p class="leave-sub">离开后这次改动不会保存</p>
          </div>
          <button class="leave-close" type="button" aria-label="留在此页" @click="leaveVisible = false">
            <el-icon :size="16"><Close /></el-icon>
          </button>
        </div>
      </template>

      <div class="leave-body">
        <p class="leave-text">
          你上传的资料或填写的内容还没有提交，现在离开的话这些修改会丢失。
        </p>
        <div class="leave-tip">想保留修改，就留在本页点「提交申报」；已经提交过的版本不受影响。</div>
      </div>

      <template #footer>
        <button class="leave-btn leave-stay" type="button" @click="leaveVisible = false">留在此页</button>
        <button class="leave-btn leave-go" type="button" @click="leavePage">放弃修改并离开</button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel {
  border: none;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

:deep(.el-card__body) {
  padding: 22px 26px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.page-title {
  margin: 0 0 8px;
  font-size: 20px;
  font-weight: 700;
  color: #1f2937;
}

.comp-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.section-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
}

.section-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: #9ca3af;
}

.team-alert {
  margin-bottom: 16px;
  border-radius: 12px;
}

.team-alert-body {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
  font-size: 13px;
  color: #6b7280;
}

.submit-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 24px;
  background: #fff;
  border: 1px solid #dbe0fe;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(23, 37, 90, 0.08);
}

.submit-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
}

.submit-desc {
  margin-top: 4px;
  font-size: 13px;
  color: #6b7280;
}

.members {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.member {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  background: #f8fafc;
  border-radius: 8px;
}

.member-name {
  font-size: 13px;
  color: #374151;
}

.me-hint {
  font-size: 12px;
  color: #9ca3af;
}

.reject-alert {
  margin-top: 14px;
  border-radius: 10px;
}

.reject-reason {
  font-size: 14px;
  line-height: 1.6;
  color: #b91c1c;
  white-space: pre-wrap;
}

.reject-tip {
  margin-top: 6px;
  font-size: 12px;
  color: #6b7280;
}

.file-row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  background: #f8fafc;
  border-radius: 12px;
}

.file-icon {
  font-size: 22px;
  color: #1d4ed8;
}

.file-info {
  flex: 1;
}

.file-name {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.file-meta {
  font-size: 12px;
  color: #9ca3af;
  margin-top: 2px;
}

.file-actions {
  display: flex;
  gap: 8px;
}

.upload-area {
  width: 100%;
}

.evidence-upload {
  width: 100%;
}

:deep(.el-upload-dragger) {
  padding: 22px 16px;
}

.upload-icon {
  font-size: 32px;
  color: #1d4ed8;
  margin-bottom: 6px;
}

.upload-text {
  font-size: 14px;
  color: #374151;
}

.upload-hint {
  font-size: 12px;
  color: #9ca3af;
  margin-top: 4px;
}

.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* 本地新增、尚未提交的文件行：蓝色虚线框，和已落库的区分开 */
.file-row--pending {
  border: 1px dashed #93c5fd;
  border-radius: 10px;
  background: #eff6ff;
}

.local-alert {
  margin-top: 12px;
  border-radius: 10px;
}

.local-alert-body {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: #6b7280;
}

.removed-bar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 10px;
  font-size: 12px;
  color: #9ca3af;
}

.member-hint {
  margin-top: 10px;
  font-size: 12px;
  color: #9ca3af;
}

.phase-hint {
  margin-top: 12px;
  font-size: 12px;
  color: #f59e0b;
}

.leader-hint {
  font-size: 13px;
  color: #9ca3af;
}

/* ---------- 离开提示弹窗 ---------- */
:global(.leave-dialog) {
  overflow: hidden;
  border-radius: 20px;
}

:global(.leave-dialog .el-dialog__header) {
  padding: 24px 26px 0;
  margin-right: 0;
  border-bottom: none;
}

:global(.leave-dialog .el-dialog__body) {
  padding: 18px 26px 6px;
}

:global(.leave-dialog .el-dialog__footer) {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding: 16px 26px 24px;
  border-top: none;
}

.leave-head {
  display: flex;
  align-items: center;
  gap: 14px;
}

/* 警示用琥珀色：提醒「会丢东西」，和主题蓝区分开 */
.leave-badge {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 16px;
  color: #fff;
  background: linear-gradient(135deg, #f59e0b, #f97316);
  box-shadow: 0 8px 18px rgba(245, 158, 11, 0.3);
  flex-shrink: 0;
}

.leave-head-text {
  flex: 1;
  min-width: 0;
}

.leave-title {
  font-size: 18px;
  font-weight: 700;
  color: #1f2937;
}

.leave-sub {
  margin: 3px 0 0;
  font-size: 12px;
  color: #9ca3af;
}

.leave-close {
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

.leave-close:hover {
  color: #1d4ed8;
  background: #eef2ff;
}

.leave-text {
  margin: 0;
  font-size: 15px;
  line-height: 1.7;
  color: #4b5563;
}

.leave-tip {
  margin-top: 12px;
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.6;
  color: #92400e;
  background: #fffbeb;
  border-radius: 12px;
}

.leave-btn {
  height: 42px;
  padding: 0 22px;
  border-radius: 999px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

/* 「留在此页」是不会丢东西的选择，所以做成醒目的主按钮 */
.leave-stay {
  color: #fff;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 8px 18px rgba(29, 78, 216, 0.28);
}

.leave-stay:hover {
  opacity: 0.92;
}

/* 「离开」会丢修改：琥珀色描边，看得出是个需要慎重的操作 */
.leave-go {
  color: #d97706;
  background: #fff;
  border: 1px solid #fcd34d;
}

.leave-go:hover {
  color: #b45309;
  background: #fffbeb;
  border-color: #f59e0b;
}

/* ---------- 提交确认弹窗（和离开提示共用头部、按钮的样式） ---------- */
:global(.submit-dialog) {
  overflow: hidden;
  border-radius: 20px;
}

:global(.submit-dialog .el-dialog__header) {
  padding: 24px 26px 0;
  margin-right: 0;
  border-bottom: none;
}

:global(.submit-dialog .el-dialog__body) {
  padding: 18px 26px 6px;
}

:global(.submit-dialog .el-dialog__footer) {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding: 16px 26px 24px;
  border-top: none;
}

.submit-badge {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 16px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  box-shadow: 0 8px 18px rgba(29, 78, 216, 0.28);
  flex-shrink: 0;
}

/* 这次提交的内容：一行一项 */
.submit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: #f9fafb;
  border-radius: 12px;
}

.submit-row + .submit-row {
  margin-top: 8px;
}

.submit-label {
  flex-shrink: 0;
  font-size: 14px;
  font-weight: 600;
  color: #374151;
}

.submit-value {
  flex: 1;
  font-size: 14px;
  color: #6b7280;
}

/* 这次有改动的项旁边的小标记 */
.submit-changed {
  padding: 2px 10px;
  font-size: 12px;
  color: #3730a3;
  background: #eef2ff;
  border-radius: 999px;
}

.submit-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.6;
  color: #3730a3;
  background: #eef2ff;
  border-radius: 12px;
}

.submit-tip .el-icon {
  flex-shrink: 0;
  color: #4f46e5;
}

.submit-cancel {
  color: #4b5563;
  background: #fff;
  border: 1px solid #e5e7eb;
}

.submit-cancel:hover {
  color: #1d4ed8;
  background: #eef2ff;
  border-color: #dbe0fe;
}
</style>
