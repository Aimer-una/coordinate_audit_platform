<script setup>
import { reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { createCompetition } from '@/api/competition'

const router = useRouter()
const formRef = ref()
const submitting = ref(false)

const COMP_TYPES = ['学科竞赛', '大创项目', '课程竞赛']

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
function validateTimes() {
  const start = toDate(form.start_time)
  const end = toDate(form.end_time)
  const rs = toDate(form.review_start)
  const re = toDate(form.review_end)
  if (start && end && end < start) return '申报截止时间不能早于开始时间'
  if (rs && re && re < rs) return '评审截止时间不能早于评审开始时间'
  if (end && rs && rs < end) return '评审开始时间不能早于申报截止时间'
  if (end && re && re < end) return '评审结束时间不能早于申报截止时间'
  return ''
}

// 选了「开放申报」时，申报开始和截止时间必须都有（和后端 check_publish 一致）
function checkPublish() {
  if (form.status === 'open' && (!form.start_time || !form.end_time)) {
    return '发布前请填写申报开始时间和申报截止时间'
  }
  return ''
}

async function handleSubmit() {
  await formRef.value.validate()
  const timeError = validateTimes()
  if (timeError) {
    ElMessage.warning(timeError)
    return
  }
  const publishError = checkPublish()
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
    // 创建成功回到列表，新比赛排在第一行
    router.push({ name: 'competitions' })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <el-button class="back-btn" link :icon="ArrowLeft" @click="router.push({ name: 'competitions' })">
      返回竞赛列表
    </el-button>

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
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.back-btn {
  align-self: flex-start;
  color: #6b7280;
}

.back-btn:hover {
  color: #1d4ed8;
}

.panel-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(23, 37, 90, 0.08);
}

:deep(.el-card__body) {
  padding: 24px 28px;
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

.submit-btn {
  min-width: 150px;
  padding-right: 26px;
  padding-left: 26px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
}

.submit-btn:hover {
  opacity: 0.9;
}

@media (max-width: 1100px) {
  .form-grid {
    grid-template-columns: 1fr 1fr;
  }

  .span-2 {
    grid-column: span 2;
  }
}
</style>
