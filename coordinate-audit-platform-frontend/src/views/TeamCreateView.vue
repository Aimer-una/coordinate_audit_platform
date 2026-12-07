<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { createTeam } from '@/api/team'
import { listCompetitions } from '@/api/competition'
import { searchUsers } from '@/api/user'

const route = useRoute()
const router = useRouter()

// 返回上一页（从「我的队伍」或比赛列表的「去组队申报」进来都适用）；
// 直接输入网址打开、没有上一页时回「我的队伍」
function goBack() {
  if (window.history.state?.back) {
    router.back()
  } else {
    router.push({ name: 'myTeams' })
  }
}

const formRef = ref()
const submitting = ref(false)
const form = reactive({
  team_name: '',
  comp_id: null,
  member_ids: [],
  teacher_ids: [],
})

const rules = {
  team_name: [{ required: true, message: '请输入队伍名称', trigger: 'blur' }],
}

// ---------- 比赛项目下拉 ----------
const competitions = ref([])
const selectedComp = computed(() =>
  competitions.value.find((c) => c.id === form.comp_id) || null,
)

// 换了比赛后，上次搜出来的老师带着旧比赛的评委标记，清空重搜
watch(
  () => form.comp_id,
  () => {
    teacherOptions.value = []
  },
)

// ---------- 队友 / 指导老师远程搜索 ----------
const studentOptions = ref([])
const teacherOptions = ref([])
const studentSearching = ref(false)
const teacherSearching = ref(false)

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
    teacherOptions.value = await searchUsers({ role: 'teacher', keyword, comp_id: form.comp_id })
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    teacherSearching.value = false
  }
}

async function handleSubmit() {
  await formRef.value.validate()
  submitting.value = true
  try {
    const data = await createTeam({
      team_name: form.team_name,
      comp_id: form.comp_id,
      member_ids: form.member_ids,
      teacher_ids: form.teacher_ids,
    })
    // 队伍里一开始只有队长；选好的队友/老师收到邀请，同意后才加入
    const invited = form.member_ids.length + form.teacher_ids.length
    ElMessage.success(
      invited
        ? `队伍「${data.team_name}」创建成功，已向 ${invited} 人发出入队邀请`
        : `队伍「${data.team_name}」创建成功，可在队伍详情页邀请队友和指导老师`,
    )
    // 绑定了比赛就直接去该比赛的申报页上传申报书；没绑比赛就去队伍详情页选择比赛
    await router.push(
      data.comp_id
        ? { name: 'applicationDetail', params: { compId: data.comp_id } }
        : { name: 'teamDetail', params: { teamId: data.id } },
    )
  } catch {
    // 错误提示已在拦截器里弹出
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  try {
    competitions.value = (await listCompetitions()).items
    // 从比赛列表页“去组队申报”跳转过来时，自动选中该比赛
    if (route.query.comp_id) {
      const comp = competitions.value.find((c) => c.id === Number(route.query.comp_id))
      if (comp && comp.phase === '报名中') {
        form.comp_id = comp.id
      }
    }
  } catch {
    // 错误提示已在拦截器里弹出
  }
})
</script>

<template>
  <div class="page">
    <el-button class="back-btn" link :icon="ArrowLeft" @click="goBack">
      返回
    </el-button>
    <el-card class="team-card" shadow="never">
      <div class="card-header">
        <div class="header-text">
          <h2 class="page-title">创建队伍</h2>
          <p class="page-desc">
            队长是你自己；可以在这里邀请队友和指导老师（对方同意后才加入），也可以创建后再邀请；提交申报前至少需要 1 名队友和 1 名指导老师
          </p>
        </div>
      </div>

      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent>
        <div class="form-grid">
          <el-form-item label="队伍名称" prop="team_name">
            <el-input v-model="form.team_name" maxlength="100" show-word-limit placeholder="给队伍起个名字" />
          </el-form-item>

          <el-form-item label="申报的比赛项目（选填）" prop="comp_id">
            <el-select
              v-model="form.comp_id"
              filterable
              clearable
              placeholder="下拉或输入搜索申报期内的比赛"
              style="width: 100%"
            >
              <el-option v-for="c in competitions" :key="c.id" :label="c.comp_name" :value="c.id">
                <div class="comp-option">
                  <span>{{ c.comp_name }}</span>
                  <span class="opt-meta">
                    {{ [c.comp_type, `队员上限 ${c.max_members}`, `导师上限 ${c.max_teachers}`].filter(Boolean).join(' · ') }}
                  </span>
                </div>
              </el-option>
            </el-select>
            <div v-if="selectedComp" class="hint">
              该比赛每队最多 {{ selectedComp.max_members }} 名队友、{{ selectedComp.max_teachers }} 名指导老师
            </div>
          </el-form-item>
        </div>
        <div class="form-grid">

          <el-form-item label="邀请队友（选填，不含自己）" prop="member_ids">
            <el-select
              v-model="form.member_ids"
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
            <div class="hint">
              只能搜索到已注册的同学；对方在「我的消息」里同意邀请后才会加入队伍。未注册的同学请先联系管理员发激活码注册
            </div>
          </el-form-item>

          <el-form-item label="邀请指导老师（选填）" prop="teacher_ids">
            <el-select
              v-model="form.teacher_ids"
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
        </div>

        <el-button
          class="submit-btn"
          type="primary"
          round
          :loading="submitting"
          @click="handleSubmit"
        >
          创建队伍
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

/* 两个字段一行，窄屏时退回一列 */
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 20px;
}

.team-card {
  border: none;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(23, 37, 90, 0.08);
}

:deep(.el-card__body) {
  padding: 28px 32px;
}

:deep(.el-dialog) {
  border-radius: 16px;
}

.card-header {
  margin-bottom: 22px;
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
  width: 100%;
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}

.submit-btn {
  min-width: 150px;
  margin-top: 6px;
  padding-right: 26px;
  padding-left: 26px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  transition: opacity 0.2s;
}

@media (max-width: 860px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}

.submit-btn:hover {
  opacity: 0.9;
}
</style>
