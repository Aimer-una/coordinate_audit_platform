<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Download, Lock, UploadFilled } from '@element-plus/icons-vue'
import {
  deleteEvidenceFile,
  deleteShenbaoDocument,
  downloadEvidenceFile,
  downloadShenbaoDocument,
  getApplication,
  uploadEvidenceFiles,
  uploadShenbaoDocument,
} from '@/api/application'

const route = useRoute()
const router = useRouter()
const compId = Number(route.params.compId)

const loading = ref(false)
const view = ref(null) // 后端聚合视图：comp + team + shenbao + zuozheng
const pickedShenbao = ref(null) // 待上传的申报书
const pendingEvidence = ref([]) // 待上传的佐证材料列表（可继续添加）
const uploading = ref(false)
const evidenceUploading = ref(false)
const downloadingId = ref(null)

const isLeader = computed(() => view.value?.team?.my_role === 'leader')
const applyStatus = computed(() => view.value?.team?.apply_status ?? null)
const shenbao = computed(() => view.value?.shenbao ?? null)
const zuozheng = computed(() => view.value?.zuozheng ?? [])
const phaseEditable = computed(() => view.value?.comp_phase === '报名中')

const ROLE = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
// 与后端 apply_team.apply_status 状态机保持一致，缺一个状态就会错误显示成“未创建”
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

function onShenbaoChange(file) {
  pickedShenbao.value = file.raw
}

// 佐证材料：选择即加入待上传列表，可继续点“添加”补传
function onEvidenceChange(file, files) {
  const dup = pendingEvidence.value.some((f) => f.name === file.name)
  if (dup) {
    ElMessage.warning(`文件 ${file.name} 已在待上传列表中`)
    return
  }
  pendingEvidence.value.push(file.raw)
}

function removePending(index) {
  pendingEvidence.value.splice(index, 1)
}

async function fetchView() {
  loading.value = true
  try {
    view.value = await getApplication(compId)
  } catch {
    // 错误提示已在拦截器里弹出（如比赛不存在）
  } finally {
    loading.value = false
  }
}

async function handleShenbaoUpload() {
  if (!pickedShenbao.value) {
    ElMessage.warning('请先选择要上传的申报书文件')
    return
  }
  try {
    await ElMessageBox.confirm(
      '上传后队伍申报状态将变为「已提交」，确认上传？',
      '上传申报书',
      { confirmButtonText: '上传并提交', cancelButtonText: '取消', type: 'info' },
    )
  } catch {
    return
  }
  uploading.value = true
  try {
    view.value = await uploadShenbaoDocument(view.value.team.id, pickedShenbao.value)
    ElMessage.success('申报书已上传，申报状态已更新为「已提交」')
    pickedShenbao.value = null
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    uploading.value = false
  }
}

async function handleShenbaoDelete() {
  // 被驳回状态下删除不改变状态（驳回结论保留），只有正常提交状态才退回草稿
  const rejected = view.value?.team?.apply_status === 'teacher_reject'
  const confirmMsg = rejected
    ? '这是被驳回的申报书，删除后申报状态仍为「已驳回」，修改好后重新上传提交即可。确认删除？'
    : '删除后申报状态将退回「草稿」，确认删除？'
  try {
    await ElMessageBox.confirm(confirmMsg, '删除申报书', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    view.value = await deleteShenbaoDocument(view.value.team.id)
    ElMessage.success(rejected ? '申报书已删除，可直接上传修改后的新申报书' : '申报书已删除，申报状态已退回「草稿」')
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

async function handleEvidenceUpload() {
  if (pendingEvidence.value.length === 0) {
    ElMessage.warning('请先选择至少一个佐证材料文件')
    return
  }
  try {
    await ElMessageBox.confirm(
      `将上传 ${pendingEvidence.value.length} 个佐证材料文件，确认？`,
      '上传佐证材料',
      { confirmButtonText: '上传', cancelButtonText: '取消', type: 'info' },
    )
  } catch {
    return
  }
  evidenceUploading.value = true
  try {
    view.value = await uploadEvidenceFiles(view.value.team.id, pendingEvidence.value)
    ElMessage.success('佐证材料上传成功')
    pendingEvidence.value = []
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    evidenceUploading.value = false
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

async function handleEvidenceDelete(att) {
  try {
    await ElMessageBox.confirm(
      `确认删除佐证材料「${att.file_name}」？`,
      '删除佐证材料',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    view.value = await deleteEvidenceFile(view.value.team.id, att.attachment_id)
    ElMessage.success('佐证材料已删除')
  } catch {
    // 错误提示已在拦截器里弹出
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

onMounted(fetchView)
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
          <div class="reject-tip">请修改申报书后删除当前申报书，再重新上传提交。</div>
        </el-alert>
      </el-card>

      <!-- 申报书 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h3 class="section-title">申报书</h3>
          </div>
        </div>

        <div v-if="shenbao" class="file-row">
          <el-icon class="file-icon"><Lock /></el-icon>
          <div class="file-info">
            <div class="file-name">{{ shenbao.file_name }}</div>
            <div class="file-meta">
              {{ formatSize(shenbao.file_size) }} · 版本 {{ shenbao.version_no }} ·
              上传时间 {{ formatTime(shenbao.create_time) }}
            </div>
          </div>
          <div class="file-actions">
            <el-button :loading="downloadingId === 'shenbao'" @click="handleShenbaoDownload">
              下载到本地
            </el-button>
            <el-button v-if="isLeader && phaseEditable" type="danger" plain @click="handleShenbaoDelete">
              删除申报书
            </el-button>
          </div>
        </div>

        <template v-else>
          <el-upload
            v-if="isLeader"
            drag
            class="upload-area"
            :auto-upload="false"
            :show-file-list="false"
            :on-change="onShenbaoChange"
            accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
          >
            <el-icon class="upload-icon"><UploadFilled /></el-icon>
            <div class="upload-text">
              {{ pickedShenbao ? pickedShenbao.name : '拖拽文件到这里，或点击选择文件' }}
            </div>
            <div class="upload-hint">仅支持 pdf / doc / docx / jpg / png，不超过 20MB</div>
          </el-upload>
          <div v-if="isLeader && pickedShenbao" class="shenbao-actions">
            <el-button type="primary" :loading="uploading" @click="handleShenbaoUpload">
              上传并提交申报
            </el-button>
          </div>
          <div v-if="!isLeader" class="leader-hint">队长尚未上传申报书，队员可在上传后下载查看</div>
        </template>

        <div v-if="!phaseEditable" class="phase-hint">
          该比赛已过申报期，申报材料不可上传或修改
        </div>
      </el-card>

      <!-- 佐证材料 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <div class="header-text">
            <h3 class="section-title">佐证材料</h3>
          </div>
        </div>

        <el-upload
          v-if="isLeader && phaseEditable"
          class="evidence-upload"
          drag
          multiple
          :auto-upload="false"
          :show-file-list="false"
          :on-change="onEvidenceChange"
          accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">选择文件加入待上传列表（可文档或图片，可继续添加）</div>
          <div class="upload-hint">仅支持 pdf / doc / docx / jpg / png，单个不超过 20MB</div>
        </el-upload>

        <div v-if="isLeader && phaseEditable && pendingEvidence.length" class="pending-list">
          <div v-for="(f, i) in pendingEvidence" :key="f.name + i" class="pending-item">
            <span class="pending-name">{{ f.name }}（{{ formatSize(f.size) }}）</span>
            <el-button link type="danger" size="small" @click="removePending(i)">移除</el-button>
          </div>
          <el-button
            type="primary"
            class="evidence-submit"
            :loading="evidenceUploading"
            @click="handleEvidenceUpload"
          >
            上传 {{ pendingEvidence.length }} 个佐证材料
          </el-button>
        </div>

        <el-empty
          v-if="zuozheng.length === 0"
          description="还没有佐证材料"
          :image-size="72"
        />
        <div v-else class="evidence-list">
          <div v-for="att in zuozheng" :key="att.attachment_id" class="file-row">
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
              <el-button
                v-if="isLeader && phaseEditable"
                size="small"
                type="danger"
                plain
                @click="handleEvidenceDelete(att)"
              >
                删除
              </el-button>
            </div>
          </div>
        </div>

        <div v-if="!isLeader && zuozheng.length" class="member-hint">佐证材料由队长上传管理，队员可下载查看</div>
      </el-card>
    </template>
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

.pending-list {
  margin-bottom: 14px;
}

.pending-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 10px;
  background: #f8fafc;
  border-radius: 8px;
  margin-bottom: 6px;
}

.pending-name {
  font-size: 13px;
  color: #374151;
}

.evidence-submit {
  width: 100%;
}

.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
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

.shenbao-actions {
  display: flex;
  justify-content: flex-end;
}

.leader-hint {
  font-size: 13px;
  color: #9ca3af;
}
</style>
