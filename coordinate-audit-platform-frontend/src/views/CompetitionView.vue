<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  createCompetition,
  listCompetitions,
  listCompetitionJudges,
  setCompetitionJudges,
  updateCompetition,
} from '@/api/competition'
import { searchUsers } from '@/api/user'

const formRef = ref()
const submitting = ref(false)
const listLoading = ref(false)
const items = ref([])

const COMP_TYPES = ['学科竞赛', '大创项目', '课程竞赛']
// 列表里展示的当前阶段（后端按时间现算返回）
const PHASE = {
  未发布: { type: 'info' },
  未开始: { type: 'warning' },
  报名中: { type: 'success' },
  待评审: { type: 'info' },
  评审中: { type: 'warning' },
  已结束: { type: 'danger' },
  已关闭: { type: 'info' },
}

// 初始值单独存一份，提交成功后整体重置（resetFields 只重置带 prop 的项，日期控件没有 prop 不会被清）
const initialForm = {
  comp_name: '',
  comp_type: '学科竞赛',
  status: 'draft',
  max_members: 5,
  max_teachers: 1,
  start_time: '',
  end_time: '',
  review_start: '',
  review_end: '',
  comp_desc: '',
}

const form = reactive({ ...initialForm })

const rules = {
  comp_name: [{ required: true, message: '请输入竞赛名称', trigger: 'blur' }],
  max_members: [{ required: true, message: '请设置每队最多队友数', trigger: 'change' }],
  max_teachers: [{ required: true, message: '请设置每队最多指导老师数', trigger: 'change' }],
}

const timeRange = computed(() => {
  const fmt = (v) => (v ? v.replace('T', ' ').slice(0, 16) : '-')
  return (start, end) => {
    const s = fmt(start)
    const e = fmt(end)
    return s === '-' && e === '-' ? '-' : `${s} ~ ${e}`
  }
})

// 时间联动：申报截止不能早于申报开始；评审开始/截止都不能早于申报截止（与后端校验一致）
// el-date-picker 的 disabledDate 只按“天”粒度过滤，精确到分钟的校验由后端兜底
const toDate = (v) => (v ? new Date(v) : null)

// 取某个时间所在“天”的零点，用于按天比较（而不是按时间戳减 24 小时）
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate())

// 禁掉 date 所在的天早于 boundary 所在的天；boundary 当天保留可选
const isDayBefore = (date, boundary) => startOfDay(date).getTime() < startOfDay(boundary).getTime()

const disableBeforeStartTime = (date) => {
  const start = toDate(form.start_time)
  return start ? isDayBefore(date, start) : false
}
const disableBeforeEndTime = (date) => {
  const end = toDate(form.end_time)
  return end ? isDayBefore(date, end) : false
}

// 申报截止时间改动后，已选的评审时间如果落在它之前就清掉，避免带着非法值提交
watch(
  () => form.end_time,
  (end) => {
    const endDate = toDate(end)
    if (!endDate) return
    if (toDate(form.review_start) && new Date(form.review_start) < endDate) form.review_start = ''
    if (toDate(form.review_end) && new Date(form.review_end) < endDate) form.review_end = ''
  },
)

// 提交前本地校验，和后端 check_times 保持一致，让用户不用等接口返回就看到提示
function validateTimes(f = form) {
  const start = toDate(f.start_time)
  const end = toDate(f.end_time)
  const rs = toDate(f.review_start)
  const re = toDate(f.review_end)
  if (start && end && end < start) return '申报截止时间不能早于开始时间'
  if (rs && re && re < rs) return '评审截止时间不能早于评审开始时间'
  if (end && rs && rs < end) return '评审开始时间不能早于申报截止时间'
  if (end && re && re < end) return '评审结束时间不能早于申报截止时间'
  return ''
}

// 选了「开放申报」时，申报开始和截止时间必须都有（和后端 check_publish 一致）
function checkPublish(f) {
  if (f.status === 'open' && (!f.start_time || !f.end_time)) {
    return '发布前请填写申报开始时间和申报截止时间'
  }
  return ''
}

// ---------- 修改比赛 ----------
const editVisible = ref(false)
const editSaving = ref(false)
const editRef = ref()
const editRow = ref({})
const editForm = reactive({ ...initialForm })

// 已发布的比赛：除四个时间外的字段全部锁定
const editPublished = computed(() => editRow.value.status === 'open')
// 已经到了的开始时间不能改（和后端的判断一致：当前时间 >= 开始时间）
const startLocked = computed(
  () => !!toDate(editForm.start_time) && new Date(editForm.start_time).getTime() <= Date.now(),
)
const reviewStartLocked = computed(
  () => !!toDate(editForm.review_start) && new Date(editForm.review_start).getTime() <= Date.now(),
)
const editDisableBeforeStartTime = (date) => {
  const start = toDate(editForm.start_time)
  return start ? isDayBefore(date, start) : false
}
const editDisableBeforeEndTime = (date) => {
  const end = toDate(editForm.end_time)
  return end ? isDayBefore(date, end) : false
}

function openEdit(row) {
  editRow.value = row
  // 后端返回的是 ISO 字符串，截到秒，和日期控件的 value-format 对上
  const time = (v) => (v ? String(v).slice(0, 19) : '')
  Object.assign(editForm, {
    comp_name: row.comp_name,
    comp_type: row.comp_type || '',
    status: row.status,
    max_members: row.max_members,
    max_teachers: row.max_teachers,
    start_time: time(row.start_time),
    end_time: time(row.end_time),
    review_start: time(row.review_start),
    review_end: time(row.review_end),
    comp_desc: row.comp_desc || '',
  })
  editVisible.value = true
}

async function handleEditSubmit() {
  await editRef.value.validate()
  const timeError = validateTimes(editForm)
  if (timeError) {
    ElMessage.warning(timeError)
    return
  }
  const publishError = checkPublish(editForm)
  if (publishError) {
    ElMessage.warning(publishError)
    return
  }
  const times = {
    start_time: editForm.start_time || null,
    end_time: editForm.end_time || null,
    review_start: editForm.review_start || null,
    review_end: editForm.review_end || null,
  }
  // 已发布只传四个时间；草稿传全部
  const data = editPublished.value
    ? times
    : {
        comp_name: editForm.comp_name,
        comp_type: editForm.comp_type || null,
        comp_desc: editForm.comp_desc || null,
        max_members: editForm.max_members,
        max_teachers: editForm.max_teachers,
        status: editForm.status,
        ...times,
      }
  editSaving.value = true
  try {
    await updateCompetition(editRow.value.id, data)
    editVisible.value = false
    ElMessage.success(editPublished.value ? '比赛时间已更新' : '比赛项目已更新')
    fetchList()
  } catch {
    // 错误提示已在拦截器里弹出（比如已开始的开始时间不能改）
  } finally {
    editSaving.value = false
  }
}

// ---------- 指定评委 ----------
const judgeVisible = ref(false)
const judgeLoading = ref(false)
const judgeSaving = ref(false)
const judgeComp = ref({})
// 名单里每个人的资料：服务器返回的评委 + 搜索出来的老师，按 id 存，方便按 id 显示姓名
const judgePeople = ref({})
// 正在编辑的名单（用户 id），点保存才提交
const judgeIds = ref([])
const judgeReason = ref('')
// 搜索老师用的下拉：选中即加入名单
const judgeSearch = ref(null)
const judgeTeacherOptions = ref([])
const judgeSearching = ref(false)

async function openJudges(row) {
  judgeComp.value = row
  judgeIds.value = []
  judgePeople.value = {}
  judgeReason.value = '只有管理员可以指定评委'
  judgeVisible.value = true
  judgeLoading.value = true
  try {
    const data = await listCompetitionJudges(row.id)
    judgeIds.value = data.judges.map((j) => j.user_id)
    judgePeople.value = Object.fromEntries(data.judges.map((j) => [j.user_id, j]))
    judgeReason.value = data.can_edit ? '' : data.lock_reason
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    judgeLoading.value = false
  }
}

async function searchJudgeTeachers(keyword) {
  if (!keyword) return
  judgeSearching.value = true
  try {
    judgeTeacherOptions.value = await searchUsers({ role: 'teacher', keyword })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    judgeSearching.value = false
  }
}

function personName(id) {
  const p = judgePeople.value[id]
  return p ? `${p.real_name}（${p.username}）` : `用户 ${id}`
}

// 下拉选中一位老师：加入名单并记下资料，下拉清空方便继续搜
watch(judgeSearch, (user) => {
  if (!user) return
  const found = judgeTeacherOptions.value.find((u) => u.id === user)
  if (found) judgePeople.value[user] = found
  if (!judgeIds.value.includes(user)) judgeIds.value.push(user)
  judgeSearch.value = null
})

async function handleJudgeSave() {
  judgeSaving.value = true
  try {
    const data = await setCompetitionJudges(judgeComp.value.id, judgeIds.value)
    judgeIds.value = data.judges.map((j) => j.user_id)
    judgePeople.value = Object.fromEntries(data.judges.map((j) => [j.user_id, j]))
    judgeVisible.value = false
    ElMessage.success(`「${judgeComp.value.comp_name}」的评委已更新，共 ${data.judges.length} 人`)
  } catch {
    // 错误提示已在拦截器里弹出（比如这位老师在该比赛里带着队伍）
  } finally {
    judgeSaving.value = false
  }
}

async function fetchList() {
  listLoading.value = true
  try {
    const data = await listCompetitions()
    items.value = data.items
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    listLoading.value = false
  }
}

async function handleSubmit() {
  await formRef.value.validate()
  const timeError = validateTimes()
  if (timeError) {
    ElMessage.warning(timeError)
    return
  }
  const publishError = checkPublish(form)
  if (publishError) {
    ElMessage.warning(publishError)
    return
  }
  submitting.value = true
  try {
    await createCompetition({
      comp_name: form.comp_name,
      comp_type: form.comp_type || null,
      comp_desc: form.comp_desc || null,
      max_members: form.max_members,
      max_teachers: form.max_teachers,
      status: form.status,
      start_time: form.start_time || null,
      end_time: form.end_time || null,
      review_start: form.review_start || null,
      review_end: form.review_end || null,
    })
    ElMessage.success('比赛项目创建成功')
    Object.assign(form, initialForm)
    formRef.value.clearValidate()
    fetchList()
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    submitting.value = false
  }
}

onMounted(fetchList)
</script>

<template>
  <div class="page">
    <!-- 创建表单 -->
    <el-card class="panel-card" shadow="never">
      <div class="card-header">
        <div class="header-text">
          <h2 class="page-title">创建比赛项目</h2>
          <p class="page-desc">
            申报期内的比赛才会出现在学生端的可选列表里；人数上限会在学生创建队伍时校验；选「开放申报」前需先填申报开始和截止时间
          </p>
        </div>
      </div>

      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent>
        <div class="form-grid">
          <el-form-item label="竞赛名称" prop="comp_name" class="span-2">
            <el-input v-model="form.comp_name" maxlength="100" placeholder="如：第十七届全国大学生程序设计竞赛校内选拔" />
          </el-form-item>
          <el-form-item label="竞赛类型">
            <el-select v-model="form.comp_type" filterable allow-create default-first-option>
              <el-option v-for="t in COMP_TYPES" :key="t" :label="t" :value="t" />
            </el-select>
          </el-form-item>
          <el-form-item label="发布状态">
            <el-select v-model="form.status">
              <el-option label="草稿（学生不可见）" value="draft" />
              <el-option label="开放申报（学生可见可报）" value="open" />
            </el-select>
          </el-form-item>
          <el-form-item label="每队最多队友数（不含队长）" prop="max_members">
            <el-input-number v-model="form.max_members" :min="1" :max="50" />
          </el-form-item>
          <el-form-item label="每队最多指导老师数" prop="max_teachers">
            <el-input-number v-model="form.max_teachers" :min="1" :max="10" />
          </el-form-item>
          <el-form-item label="申报开始时间">
            <el-date-picker
              v-model="form.start_time"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选填"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="申报截止时间">
            <el-date-picker
              v-model="form.end_time"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选填"
              :disabled-date="disableBeforeStartTime"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="评审开始时间">
            <el-date-picker
              v-model="form.review_start"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选填"
              :disabled-date="disableBeforeEndTime"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="评审截止时间">
            <el-date-picker
              v-model="form.review_end"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选填"
              :disabled-date="disableBeforeEndTime"
              style="width: 100%"
            />
          </el-form-item>
        </div>
        <el-form-item label="竞赛简介 / 申报要求">
          <el-input v-model="form.comp_desc" type="textarea" :rows="3" maxlength="2000" show-word-limit placeholder="选填" />
        </el-form-item>
        <el-button
          class="submit-btn"
          type="primary"
          :loading="submitting"
          @click="handleSubmit"
        >
          创建比赛项目
        </el-button>
      </el-form>
    </el-card>

    <!-- 列表 -->
    <el-card class="panel-card" shadow="never">
      <div class="card-header">
        <div class="header-text">
          <h2 class="page-title">竞赛列表</h2>
        </div>
      </div>
      <el-table v-loading="listLoading" :data="items" stripe>
        <el-table-column prop="comp_name" label="竞赛名称" min-width="220" show-overflow-tooltip />
        <el-table-column label="类型" width="110">
          <template #default="{ row }">{{ row.comp_type || '-' }}</template>
        </el-table-column>
        <el-table-column label="当前阶段" width="100">
          <template #default="{ row }">
            <el-tag :type="PHASE[row.phase]?.type || 'info'">{{ row.phase }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="申报时间" min-width="200">
          <template #default="{ row }">{{ timeRange(row.start_time, row.end_time) }}</template>
        </el-table-column>
        <el-table-column label="队友上限" width="90" align="center">
          <template #default="{ row }">{{ row.max_members }}</template>
        </el-table-column>
        <el-table-column label="导师上限" width="90" align="center">
          <template #default="{ row }">{{ row.max_teachers }}</template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ row.create_time?.replace('T', ' ').slice(0, 19) }}</template>
        </el-table-column>
        <el-table-column label="评委" width="110" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="openJudges(row)">指定评委</el-button>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" align="center">
          <template #default="{ row }">
            <!-- 已关闭的比赛是终态，不能再改 -->
            <el-button link type="primary" :disabled="row.status === 'closed'" @click="openEdit(row)">
              修改
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>

  <!-- 指定评委：从教师里选；该比赛队伍的指导老师不能当评委；评审开始后锁定 -->
  <el-dialog v-model="judgeVisible" :title="`指定评委：${judgeComp.comp_name ?? ''}`" width="560px">
    <div v-loading="judgeLoading" class="judge-body">
      <el-alert
        v-if="judgeReason"
        class="edit-alert"
        type="warning"
        :closable="false"
        show-icon
        :title="judgeReason"
      />
      <p v-else class="judge-tip">
        只能从教师里选。已经是该比赛队伍指导老师（或收到邀请还没答复）的老师不能当评委；反过来，评委也不能再带该比赛的队伍。评审开始后名单锁定
      </p>
      <el-select
        v-if="!judgeReason"
        v-model="judgeSearch"
        class="judge-search"
        filterable
        remote
        clearable
        :remote-method="searchJudgeTeachers"
        :loading="judgeSearching"
        placeholder="输入工号或姓名搜索教师，选中即加入名单"
      >
        <el-option
          v-for="u in judgeTeacherOptions"
          :key="u.id"
          :label="`${u.real_name}（${u.username}）`"
          :value="u.id"
          :disabled="judgeIds.includes(u.id)"
        >
          <div class="comp-option">
            <span>{{ u.real_name }}（{{ u.username }}）{{ judgeIds.includes(u.id) ? '已在名单中' : '' }}</span>
            <span class="opt-meta">{{ u.academy || '' }}</span>
          </div>
        </el-option>
      </el-select>
      <div class="judge-list">
        <div v-for="id in judgeIds" :key="id" class="judge-row">
          <span class="judge-name">{{ personName(id) }}</span>
          <span class="judge-meta">{{ judgePeople[id]?.academy || '' }}</span>
          <el-button
            v-if="!judgeReason"
            link
            type="danger"
            size="small"
            @click="judgeIds = judgeIds.filter((x) => x !== id)"
          >
            移除
          </el-button>
        </div>
        <p v-if="!judgeLoading && !judgeIds.length" class="judge-empty">
          {{ judgeReason ? '这场比赛还没有指定评委' : '还没有指定评委，在上方搜索教师加入名单' }}
        </p>
      </div>
    </div>
    <template #footer>
      <el-button @click="judgeVisible = false">{{ judgeReason ? '关闭' : '取消' }}</el-button>
      <el-button v-if="!judgeReason" type="primary" :loading="judgeSaving" @click="handleJudgeSave">保存名单</el-button>
    </template>
  </el-dialog>

  <!-- 修改弹窗：草稿全可改；已发布只有四个时间能改，已开始的开始时间锁定 -->
  <el-dialog v-model="editVisible" :title="`修改比赛项目：${editRow.comp_name ?? ''}`" width="860px">
    <el-alert
      v-if="editPublished"
      class="edit-alert"
      type="info"
      :closable="false"
      show-icon
      title="比赛已发布：只能修改申报和评审的起止时间；已经到点的「开始时间」不能再修改"
    />
    <el-form ref="editRef" :model="editForm" :rules="rules" label-position="top" @submit.prevent>
      <div class="form-grid">
        <el-form-item label="竞赛名称" prop="comp_name" class="span-2">
          <el-input v-model="editForm.comp_name" maxlength="100" :disabled="editPublished" />
        </el-form-item>
        <el-form-item label="竞赛类型">
          <el-select v-model="editForm.comp_type" filterable allow-create default-first-option :disabled="editPublished">
            <el-option v-for="t in COMP_TYPES" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <!-- 已发布后状态不能再改，所以只在草稿时显示 -->
        <el-form-item v-if="!editPublished" label="发布状态">
          <el-select v-model="editForm.status">
            <el-option label="草稿（学生不可见）" value="draft" />
            <el-option label="开放申报（学生可见可报）" value="open" />
          </el-select>
        </el-form-item>
        <el-form-item label="每队最多队友数（不含队长）" prop="max_members">
          <el-input-number v-model="editForm.max_members" :min="1" :max="50" :disabled="editPublished" />
        </el-form-item>
        <el-form-item label="每队最多指导老师数" prop="max_teachers">
          <el-input-number v-model="editForm.max_teachers" :min="1" :max="10" :disabled="editPublished" />
        </el-form-item>
        <el-form-item label="申报开始时间">
          <el-date-picker
            v-model="editForm.start_time"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选填"
            style="width: 100%"
            :disabled="editPublished && startLocked"
          />
          <div v-if="editPublished && startLocked" class="lock-tip">申报已开始，不能修改</div>
        </el-form-item>
        <el-form-item label="申报截止时间">
          <el-date-picker
            v-model="editForm.end_time"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选填"
            style="width: 100%"
            :disabled-date="editDisableBeforeStartTime"
          />
        </el-form-item>
        <el-form-item label="评审开始时间">
          <el-date-picker
            v-model="editForm.review_start"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选填"
            style="width: 100%"
            :disabled-date="editDisableBeforeEndTime"
            :disabled="editPublished && reviewStartLocked"
          />
          <div v-if="editPublished && reviewStartLocked" class="lock-tip">评审已开始，不能修改</div>
        </el-form-item>
        <el-form-item label="评审截止时间">
          <el-date-picker
            v-model="editForm.review_end"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选填"
            style="width: 100%"
            :disabled-date="editDisableBeforeEndTime"
          />
        </el-form-item>
      </div>
      <el-form-item label="竞赛简介 / 申报要求">
        <el-input
          v-model="editForm.comp_desc"
          type="textarea"
          :rows="3"
          maxlength="2000"
          show-word-limit
          placeholder="选填"
          :disabled="editPublished"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="editVisible = false">取消</el-button>
      <el-button type="primary" :loading="editSaving" @click="handleEditSubmit">保存修改</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(23, 37, 90, 0.08);
}

:deep(.el-card__body) {
  padding: 24px 28px;
}

:deep(.el-dialog) {
  border-radius: 16px;
}

.card-header {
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 0 16px;
}

.span-2 {
  grid-column: span 2;
}

.judge-tip {
  margin: 0 0 12px;
  font-size: 13px;
  line-height: 1.6;
  color: #9ca3af;
}

.judge-search {
  width: 100%;
}

.judge-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
  min-height: 48px;
}

.judge-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  background: #f8fafc;
  border-radius: 8px;
}

.judge-name {
  font-size: 14px;
  color: #1f2937;
}

.judge-meta {
  flex: 1;
  font-size: 12px;
  color: #c0c4cc;
}

.judge-empty {
  margin: 0;
  padding: 16px 0;
  text-align: center;
  font-size: 13px;
  color: #c0c4cc;
}

.edit-alert {
  margin-bottom: 16px;
}

.lock-tip {
  width: 100%;
  margin-top: 4px;
  font-size: 12px;
  color: #b45309;
}

.submit-btn {
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  transition: opacity 0.2s;
}

.submit-btn:hover {
  opacity: 0.9;
}
</style>
