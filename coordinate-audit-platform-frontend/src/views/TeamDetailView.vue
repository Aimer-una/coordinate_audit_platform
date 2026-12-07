<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Trophy, UserFilled, Flag, SwitchButton, Clock } from '@element-plus/icons-vue'
import {
  cancelInvitation,
  getMemberDetail,
  getTeamDetail,
  dissolveTeam,
  inviteTeamMembers,
  leaveTeam,
  removeTeamMember,
  setTeamCompetition,
} from '@/api/team'
import { searchUsers } from '@/api/user'
import { listCompetitions } from '@/api/competition'

const route = useRoute()
const router = useRouter()
const teamId = Number(route.params.teamId)

const loading = ref(false)
const saving = ref(false)
const team = ref(null) // 后端队伍详情：名称 / 状态 / 我的身份 / 关联比赛 / 成员
const competitions = ref([]) // 学生可见的比赛列表，下拉里只放「报名中」的
const pickedCompId = ref(null) // 下拉里选中的比赛
const confirmVisible = ref(false)

// 成员信息弹窗（和老师端的一样：学号/工号、学院、届/班级、联系方式）
const memberDialogVisible = ref(false)
const memberLoading = ref(false)
const memberDetail = ref(null)
const ROLE_LABEL = { leader: '队长', member: '队友', teacher: '指导老师' }

const ROLE = {
  leader: { label: '队长', type: 'primary' },
  member: { label: '队友', type: 'info' },
  teacher: { label: '指导老师', type: 'success' },
}
const ROLE_ORDER = { leader: 0, member: 1, teacher: 2 }
// 与后端 apply_team.apply_status 状态机保持一致
const APPLY_STATUS = {
  draft: { label: '草稿（未提交申报）', type: 'info' },
  submitted: { label: '已提交申报，等待指导老师审核', type: 'warning' },
  teacher_pass: { label: '指导老师已通过', type: 'success' },
  teacher_reject: { label: '被指导老师驳回，请修改后重新提交', type: 'danger' },
}
const PHASE = {
  未发布: { type: 'info' },
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}

// 成员按 队长→队友→导师 排序展示
const sortedMembers = computed(() =>
  [...(team.value?.members ?? [])].sort(
    (a, b) => (ROLE_ORDER[a.member_role] ?? 9) - (ROLE_ORDER[b.member_role] ?? 9),
  ),
)
// 当前队伍自己的队友数（不含队长）和导师数，用来和比赛的人数上限对比
const memberCount = computed(() => sortedMembers.value.filter((m) => m.member_role === 'member').length)
const teacherCount = computed(() => sortedMembers.value.filter((m) => m.member_role === 'teacher').length)
// 下拉里能选的比赛：报名中，且不是已经关联的那个
const selectableComps = computed(() =>
  competitions.value.filter((c) => c.phase === '报名中' && c.id !== team.value?.comp_id),
)
const pickedComp = computed(() => selectableComps.value.find((c) => c.id === pickedCompId.value) || null)
// 队伍人数超过所选比赛的上限：后端也会拦，这里提前把按钮禁掉并说明原因
const pickedOverflow = computed(() => {
  if (!pickedComp.value) return ''
  if (memberCount.value > pickedComp.value.max_members) {
    return `该比赛每队最多 ${pickedComp.value.max_members} 名队友，当前队伍有 ${memberCount.value} 名`
  }
  if (teacherCount.value > pickedComp.value.max_teachers) {
    return `该比赛最多 ${pickedComp.value.max_teachers} 名指导老师，当前队伍有 ${teacherCount.value} 名`
  }
  return ''
})
const isChanging = computed(() => Boolean(team.value?.comp_id))

// 不能换比赛的原因（只有队长 + 未提交过申报才能换）
const lockReason = computed(() => {
  if (!team.value) return ''
  if (team.value.my_role !== 'leader') return '只有队长可以给队伍选择比赛'
  if (team.value.apply_status !== 'draft') return '队伍已提交过申报，不能再更换比赛'
  return ''
})

// ---------- 移出成员 / 退出队伍 / 解散队伍 ----------
// 和邀请、换比赛同一条规则：队伍提交过申报后成员就固定了
const membersEditable = computed(() => team.value?.apply_status === 'draft')
// 只有队长能移出别人；队长自己不能被移出，要用「退出队伍」
const canRemove = computed(() => canInvite.value && membersEditable.value)
// 队长退出时可以接任的队友（队长只能是学生，所以指导老师不行）
const successorOptions = computed(() =>
  (team.value?.members ?? []).filter((m) => m.member_role === 'member'),
)
// 解散：队长 + 没提交过申报 + 队伍里只有队长一个人
const canDissolve = computed(
  () => canInvite.value && (team.value?.members ?? []).length === 1,
)

const leaveVisible = ref(false)
const leaving = ref(false)
const newLeaderId = ref(null)
// 当前用户是不是队长（决定退出时要不要选接任人）
const isLeader = computed(() => team.value?.my_role === 'leader')

function openLeave() {
  newLeaderId.value = null
  leaveVisible.value = true
}

async function afterGone(message) {
  ElMessage.success(message)
  await router.push({ name: 'myTeams' })
}

async function handleLeave() {
  // 队长退出必须选一名队友接任；没有队友可选时只能解散
  if (isLeader.value && !newLeaderId.value) {
    ElMessage.warning('请先选择一位队友接任队长')
    return
  }
  leaving.value = true
  try {
    await leaveTeam(teamId, newLeaderId.value)
    leaveVisible.value = false
    await afterGone(isLeader.value ? '已转让队长并退出队伍' : '已退出队伍')
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    leaving.value = false
  }
}

async function handleRemove(m) {
  try {
    await ElMessageBox.confirm(
      `把「${m.real_name}」移出队伍？对方会收到一条通知，之后还可以重新邀请。`,
      '移出成员',
      { confirmButtonText: '确认移出', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await removeTeamMember(teamId, m.user_id)
    ElMessage.success(`已把「${m.real_name}」移出队伍`)
    await fetchDetail()
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

async function handleDissolve() {
  try {
    await ElMessageBox.confirm(
      `解散队伍「${team.value?.team_name}」？解散后无法恢复，还没处理的邀请会一并作废。`,
      '解散队伍',
      { confirmButtonText: '确认解散', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await dissolveTeam(teamId)
    await afterGone('队伍已解散')
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

// ---------- 邀请成员 ----------
// 建队时队伍里只有队长；队友/老师收到邀请、同意后才加入。提交申报前各至少需要 1 人
const INVITE_STATUS = {
  pending: { label: '待确认', type: 'warning' },
  accepted: { label: '已同意', type: 'success' },
  rejected: { label: '已拒绝', type: 'info' },
  left: { label: '已退出', type: 'info' },
  kicked: { label: '已移出', type: 'info' },
}
// 只有队长、且队伍还没提交过申报时才能邀请 / 撤回
const canInvite = computed(
  () => team.value?.my_role === 'leader' && team.value?.apply_status === 'draft',
)
const teamFull = computed(() => memberCount.value > 0 && teacherCount.value > 0)

const inviteVisible = ref(false)
const inviting = ref(false)
const inviteForm = reactive({ member_ids: [], teacher_ids: [] })
const studentOptions = ref([])
const teacherOptions = ref([])
const studentSearching = ref(false)
const teacherSearching = ref(false)
const teamComp = computed(() => competitions.value.find((c) => c.id === team.value?.comp_id) || null)
const inviteHint = computed(() =>
  [
    teamComp.value &&
      `该比赛每队最多 ${teamComp.value.max_members} 名队友、${teamComp.value.max_teachers} 名指导老师（已加入和待确认的邀请都算）`,
    '对方会在「我的消息」里收到邀请，同意后才加入队伍',
  ]
    .filter(Boolean)
    .join('；'),
)

async function searchStudents(keyword) {
  if (!keyword) return
  studentSearching.value = true
  try {
    studentOptions.value = await searchUsers({ role: 'student', keyword })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    studentSearching.value = false
  }
}

async function searchTeachers(keyword) {
  if (!keyword) return
  teacherSearching.value = true
  try {
    teacherOptions.value = await searchUsers({ role: 'teacher', keyword, comp_id: team.comp_id })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    teacherSearching.value = false
  }
}

function openInvite() {
  inviteForm.member_ids = []
  inviteForm.teacher_ids = []
  studentOptions.value = []
  teacherOptions.value = []
  inviteVisible.value = true
}

// 发出邀请：后端会拦重复邀请、超过人数上限、已在队伍里的情况
async function handleSubmitInvite() {
  const count = inviteForm.member_ids.length + inviteForm.teacher_ids.length
  if (!count) {
    ElMessage.warning('请至少选择一位要邀请的队友或指导老师')
    return
  }
  inviting.value = true
  try {
    await inviteTeamMembers(teamId, {
      member_ids: inviteForm.member_ids,
      teacher_ids: inviteForm.teacher_ids,
    })
    ElMessage.success(`已向 ${count} 人发出入队邀请`)
    inviteVisible.value = false
    await fetchDetail()
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    inviting.value = false
  }
}

// 退出了 / 被移出的人可以重新邀请：按他原来的身份再发一次邀请
async function handleReinvite(inv) {
  const roleLabel = ROLE_LABEL[inv.invite_role]
  try {
    await ElMessageBox.confirm(
      `重新邀请「${inv.real_name}」以${roleLabel}身份加入队伍？对方需要在「我的消息」里同意。`,
      '重新邀请',
      { confirmButtonText: '发出邀请', cancelButtonText: '取消', type: 'info' },
    )
  } catch {
    return
  }
  try {
    const key = inv.invite_role === 'teacher' ? 'teacher_ids' : 'member_ids'
    await inviteTeamMembers(teamId, { member_ids: [], teacher_ids: [], [key]: [inv.user_id] })
    ElMessage.success(`已重新邀请「${inv.real_name}」`)
    await fetchDetail()
  } catch {
    // 错误提示已在拦截器里弹出（比如人数已满）
  }
}

async function handleCancelInvite(inv) {
  try {
    await ElMessageBox.confirm(
      `撤回对「${inv.real_name}」的邀请？撤回后对方不能再处理这条邀请`,
      '撤回邀请',
      { confirmButtonText: '确认撤回', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await cancelInvitation(teamId, inv.message_id)
    ElMessage.success('已撤回邀请')
    await fetchDetail()
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

const formatTime = (v) => (v ? v.replace('T', ' ').slice(0, 16) : '')

async function fetchDetail() {
  loading.value = true
  try {
    team.value = await getTeamDetail(teamId)
    pickedCompId.value = null
  } catch {
    // 错误提示已在拦截器里弹出（如不在该队伍中）
  } finally {
    loading.value = false
  }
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

function openConfirm() {
  confirmVisible.value = true
}

// 确认后调接口：后端会再校验比赛阶段、人数上限、队员是否已报过该比赛
async function handleConfirm() {
  saving.value = true
  try {
    team.value = await setTeamCompetition(teamId, pickedCompId.value)
    confirmVisible.value = false
    pickedCompId.value = null
    ElMessage.success(`已${isChanging.value ? '更换' : '关联'}比赛「${team.value.comp_name}」`)
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  fetchDetail()
  try {
    competitions.value = (await listCompetitions()).items
  } catch {
    // 错误提示已在拦截器里弹出
  }
})
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-header">
      <div>
        <el-button link @click="router.push({ name: 'myTeams' })">← 返回我的队伍</el-button>
      </div>
      <div v-if="team" class="head-row">
        <span class="team-icon"><el-icon :size="18"><Trophy /></el-icon></span>
        <h2 class="page-title">{{ team.team_name }}</h2>
        <el-tag :type="APPLY_STATUS[team.apply_status]?.type || 'info'">
          {{ APPLY_STATUS[team.apply_status]?.label || team.apply_status }}
        </el-tag>
        <el-tag :type="ROLE[team.my_role]?.type || 'info'" effect="plain">
          {{ ROLE[team.my_role]?.label || team.my_role }}
        </el-tag>

        <!-- 提交申报前：谁都能退出；队长另外可以解散只剩自己一个人的队伍 -->
        <div v-if="membersEditable" class="head-actions">
          <el-button v-if="canDissolve" type="danger" plain @click="handleDissolve">解散队伍</el-button>
          <el-button type="danger" plain @click="openLeave">退出队伍</el-button>
        </div>
      </div>
      <p class="page-desc">
        创建时间 {{ formatTime(team?.create_time) }}
        <template v-if="team && !membersEditable">· 队伍已提交过申报，成员不能再变动</template>
      </p>
    </div>

    <div v-if="team" class="grid">
      <!-- 关联比赛 -->
      <el-card class="panel" shadow="never">
        <div class="card-header">
          <h3 class="section-title"><el-icon><Flag /></el-icon>关联比赛</h3>
          <p class="section-sub">队伍要关联比赛后才能申报，一个比赛每人只能参加一支队伍</p>
        </div>

        <div v-if="team.comp_id" class="comp-box">
          <div class="comp-main">
            <div class="comp-name">{{ team.comp_name }}</div>
            <el-tag :type="PHASE[team.comp_phase]?.type || 'info'" size="small">{{ team.comp_phase }}</el-tag>
          </div>
          <el-button
            v-if="team.comp_phase === '报名中'"
            type="primary"
            plain
            @click="router.push({ name: 'applicationDetail', params: { compId: team.comp_id } })"
          >
            去申报页
          </el-button>
        </div>
        <el-empty v-else description="暂未关联比赛项目" :image-size="72" />

        <!-- 队长 + 还没提交过申报：可以绑定 / 更换比赛 -->
        <template v-if="!lockReason">
          <div class="pick-row">
            <el-select
              v-model="pickedCompId"
              filterable
              placeholder="下拉或输入搜索报名期内的比赛"
              style="flex: 1"
            >
              <el-option v-for="c in selectableComps" :key="c.id" :label="c.comp_name" :value="c.id">
                <div class="comp-option">
                  <span>{{ c.comp_name }}</span>
                  <span class="opt-meta">
                    队友上限 {{ c.max_members }} · 导师上限 {{ c.max_teachers }}
                  </span>
                </div>
              </el-option>
            </el-select>
            <el-button type="primary" :disabled="!pickedCompId" @click="openConfirm">
              {{ isChanging ? '更换比赛' : '关联比赛' }}
            </el-button>
          </div>
          <div v-if="pickedOverflow" class="overflow-hint">{{ pickedOverflow }}</div>
          <div v-else-if="isChanging" class="hint">提交申报前可以换成别的比赛，提交后就不能再换了</div>
        </template>
        <div v-else class="lock-hint">{{ lockReason }}</div>
      </el-card>

      <!-- 成员名单 -->
      <el-card class="panel" shadow="never">
        <div class="card-header card-header--row">
          <div>
            <h3 class="section-title"><el-icon><UserFilled /></el-icon>成员名单</h3>
            <p class="section-sub">
              共 {{ team.members.length }} 人：队长 1 名、队友 {{ memberCount }} 名、指导老师 {{ teacherCount }} 名
              <template v-if="canInvite && !teamFull">（提交申报前队友和指导老师至少各需要 1 名）</template>
            </p>
          </div>
          <el-button v-if="canInvite" type="primary" plain @click="openInvite">继续邀请</el-button>
        </div>
        <div class="members">
          <div
            v-for="m in sortedMembers"
            :key="m.user_id"
            class="member member--clickable"
            title="点击查看详细信息"
            @click="openMemberDialog(m)"
          >
            <span class="member-name">{{ m.real_name }}</span>
            <div class="member-actions" @click.stop>
              <el-tag :type="ROLE[m.member_role]?.type || 'info'" size="small" effect="plain">
                {{ ROLE[m.member_role]?.label || m.member_role }}
              </el-tag>
              <el-button
                v-if="canRemove && m.member_role !== 'leader'"
                link
                type="danger"
                size="small"
                @click="handleRemove(m)"
              >
                移出
              </el-button>
            </div>
          </div>
        </div>

        <!-- 邀请记录：每个人是 待确认 / 已同意 / 已拒绝 -->
        <template v-if="team.invitations?.length">
          <div class="invite-title">邀请记录</div>
          <div class="members">
            <div v-for="inv in team.invitations" :key="inv.message_id" class="member">
              <div class="invite-info">
                <span class="member-name">{{ inv.real_name }}</span>
                <span class="invite-role">{{ ROLE_LABEL[inv.invite_role] }}</span>
                <el-tag :type="INVITE_STATUS[inv.status]?.type || 'info'" size="small" effect="light">
                  {{ INVITE_STATUS[inv.status]?.label || inv.status }}
                </el-tag>
                <span v-if="inv.status === 'rejected' && inv.reject_reason" class="invite-reason">
                  理由：{{ inv.reject_reason }}
                </span>
              </div>
              <el-button
                v-if="canInvite && inv.status === 'pending'"
                link
                type="danger"
                size="small"
                @click="handleCancelInvite(inv)"
              >
                撤回
              </el-button>
              <el-button
                v-if="canInvite && (inv.status === 'left' || inv.status === 'kicked')"
                link
                type="primary"
                size="small"
                @click="handleReinvite(inv)"
              >
                重新邀请
              </el-button>
            </div>
          </div>
        </template>

        <!-- 队伍动态：发生过的事（退出 / 被移出 / 队长转让），按时间倒序 -->
        <template v-if="team.events?.length">
          <div class="invite-title">队伍动态</div>
          <div class="members">
            <div v-for="ev in team.events" :key="ev.event_type + ev.create_time" class="event">
              <el-icon class="event-icon"><Clock /></el-icon>
              <span class="event-text">{{ ev.text }}</span>
              <span class="event-time">{{ formatTime(ev.create_time) }}</span>
            </div>
          </div>
        </template>
      </el-card>
    </div>

    <!-- 邀请弹窗：选队友和指导老师，对方在「我的消息」里同意后才加入 -->
    <el-dialog v-model="inviteVisible" title="邀请队友和指导老师" width="520px" class="team-dialog">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="邀请队友">
          <el-select
            v-model="inviteForm.member_ids"
            multiple
            filterable
            remote
            :remote-method="searchStudents"
            :loading="studentSearching"
            placeholder="输入学号或姓名搜索，选中即添加"
            style="width: 100%"
          >
            <el-option
              v-for="u in studentOptions"
              :key="u.id"
              :label="`${u.real_name}（${u.username}）`"
              :value="u.id"
            >
              <div class="comp-option">
                <span>{{ u.real_name }}（{{ u.username }}）</span>
                <span class="opt-meta">{{ u.academy || '' }}</span>
              </div>
            </el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="邀请指导老师">
          <el-select
            v-model="inviteForm.teacher_ids"
            multiple
            filterable
            remote
            :remote-method="searchTeachers"
            :loading="teacherSearching"
            placeholder="输入工号或姓名搜索，选中即添加"
            style="width: 100%"
          >
            <el-option
              v-for="u in teacherOptions"
              :key="u.id"
              :label="`${u.real_name}（${u.username}）`"
              :value="u.id"
              :disabled="u.is_judge"
            >
              <div class="comp-option">
                <span>{{ u.real_name }}（{{ u.username }}）</span>
                <span class="opt-meta">
                  {{ u.is_judge ? '该比赛评委，不能担任指导老师' : u.academy || '' }}
                </span>
              </div>
            </el-option>
          </el-select>
        </el-form-item>
      </el-form>
      <p class="hint">{{ inviteHint }}</p>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="inviteVisible = false">取消</el-button>
          <el-button type="primary" :loading="inviting" @click="handleSubmitInvite">发出邀请</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 成员信息弹窗 -->
    <el-dialog v-model="memberDialogVisible" title="成员信息" width="400px" class="team-dialog">
      <div v-loading="memberLoading" class="member-detail">
        <template v-if="memberDetail">
          <div class="md-head">
            <span class="member-avatar">{{ memberDetail.real_name.slice(0, 1) }}</span>
            <div class="md-head-text">
              <div class="md-name">{{ memberDetail.real_name }}</div>
              <el-tag
                :type="memberDetail.member_role === 'teacher' ? 'success' : 'primary'"
                size="small"
                effect="light"
                round
              >
                {{ ROLE_LABEL[memberDetail.member_role] || memberDetail.member_role }}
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
            <!-- 届/班级仅学生展示：老师没有这两个信息 -->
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
        <el-empty v-else-if="!memberLoading" description="未能获取成员信息" :image-size="64" />
      </div>
    </el-dialog>

    <!-- 退出队伍：队长要选一个队友接任；其他人确认一次即可 -->
    <el-dialog v-model="leaveVisible" width="460px" class="team-dialog" :show-close="false">
      <div class="dialog-body">
        <span class="dialog-badge dialog-badge--danger"><el-icon :size="20"><SwitchButton /></el-icon></span>
        <template v-if="isLeader">
          <h3 class="dialog-title">退出队伍「{{ team?.team_name }}」？</h3>
          <p class="dialog-desc">队长退出前，需要选一位队友接任队长。</p>
          <el-radio-group v-if="successorOptions.length" v-model="newLeaderId" class="successor-list">
            <el-radio v-for="m in successorOptions" :key="m.user_id" :value="m.user_id" border>
              {{ m.real_name }}
            </el-radio>
          </el-radio-group>
          <p v-else class="dialog-desc dialog-desc--warn">
            队伍里现在只有你一个人，没有队友可以接任队长。你可以直接解散这支队伍。
          </p>
        </template>
        <template v-else>
          <h3 class="dialog-title">退出队伍「{{ team?.team_name }}」？</h3>
          <p class="dialog-desc">退出后你不再是这支队伍的成员，队长会收到通知。对方可以重新邀请你。</p>
        </template>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="leaveVisible = false">再想想</el-button>
          <el-button
            v-if="isLeader && !successorOptions.length"
            type="danger"
            plain
            @click="leaveVisible = false"
          >
            关闭
          </el-button>
          <el-button v-else type="danger" :loading="leaving" @click="handleLeave">确认退出</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 确认弹窗：把「从哪个比赛换到哪个比赛」讲清楚 -->
    <el-dialog v-model="confirmVisible" width="440px" class="team-dialog" :show-close="false">
      <div class="dialog-body">
        <span class="dialog-badge"><el-icon :size="20"><Flag /></el-icon></span>
        <h3 class="dialog-title">{{ isChanging ? '更换队伍的比赛？' : '给队伍关联比赛？' }}</h3>
        <p class="dialog-desc">
          <template v-if="isChanging">
            将从「{{ team?.comp_name }}」换到「{{ pickedComp?.comp_name }}」。提交申报后就不能再换了。
          </template>
          <template v-else>
            队伍「{{ team?.team_name }}」将关联比赛「{{ pickedComp?.comp_name }}」，之后就可以去申报页上传申报书。
          </template>
        </p>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="confirmVisible = false">再想想</el-button>
          <el-button type="primary" :loading="saving" @click="handleConfirm">
            {{ isChanging ? '确认更换' : '确认关联' }}
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page {
  max-width: 960px;
  margin: 0 auto;
}

.page-header {
  margin-bottom: 18px;
}

.head-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 8px 0 6px;
}

.team-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.head-actions {
  display: flex;
  gap: 10px;
  margin-left: auto;
}

.member-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.successor-list {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
  margin-top: 16px;
}

.successor-list :deep(.el-radio) {
  margin: 0;
  height: auto;
  padding: 10px 14px;
}

.successor-list :deep(.el-radio.is-bordered.is-checked) {
  border-color: #1d4ed8;
  background: #eef2ff;
}

.dialog-badge--danger {
  background: linear-gradient(135deg, #ef4444, #f97316);
}

.dialog-desc--warn {
  margin-top: 10px;
  color: #b45309;
}

.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: #1f2937;
}

.page-desc {
  margin: 0;
  font-size: 13px;
  color: #9ca3af;
}

.grid {
  display: grid;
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
  margin-bottom: 16px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 6px;
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
}

.section-title .el-icon {
  color: #1d4ed8;
}

.section-sub {
  margin: 0;
  font-size: 12px;
  color: #9ca3af;
}

.comp-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  margin-bottom: 16px;
  background: #f8fafc;
  border-radius: 12px;
}

.comp-main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.comp-name {
  font-size: 15px;
  font-weight: 600;
  color: #1f2937;
}

.pick-row {
  display: flex;
  gap: 10px;
  margin-top: 16px;
}

.comp-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.opt-meta {
  font-size: 12px;
  color: #9ca3af;
}

.hint {
  margin-top: 6px;
  font-size: 12px;
  color: #909399;
}

.overflow-hint {
  margin-top: 6px;
  font-size: 12px;
  color: #dc2626;
}

.card-header--row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.invite-title {
  padding-top: 14px;
  margin-top: 6px;
  margin-bottom: 10px;
  font-size: 14px;
  font-weight: 700;
  color: #1f2937;
  border-top: 1px solid #f1f5f9;
}

.invite-info {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}

.invite-role,
.invite-reason {
  font-size: 12px;
  color: #9ca3af;
}

.event {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  background: #f8fafc;
  border-radius: 8px;
}

.event-icon {
  color: #9ca3af;
  flex-shrink: 0;
}

.event-text {
  flex: 1;
  font-size: 13px;
  color: #4b5563;
}

.event-time {
  font-size: 12px;
  color: #c0c4cc;
}

.lock-hint {
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 13px;
  color: #909399;
  background: #f8fafc;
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
  padding: 8px 12px;
  background: #f8fafc;
  border-radius: 8px;
}

.member--clickable {
  cursor: pointer;
  transition: background 0.2s;
}

.member--clickable:hover {
  background: #eef2ff;
}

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

.member-name {
  font-size: 13px;
  color: #374151;
}

/* 确认弹窗：和老师端审核弹窗同一套蓝色风格 */
:deep(.team-dialog) {
  border-radius: 16px;
}

.dialog-body {
  padding: 8px 4px 0;
  text-align: center;
}

.dialog-badge {
  display: inline-grid;
  place-items: center;
  width: 48px;
  height: 48px;
  margin-bottom: 12px;
  border-radius: 50%;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.dialog-title {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.dialog-desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: #6b7280;
}

.dialog-footer {
  display: flex;
  justify-content: center;
  gap: 12px;
}

.dialog-footer .el-button--primary {
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}
</style>
