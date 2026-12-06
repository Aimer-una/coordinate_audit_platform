<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createTeam } from '@/api/team'
import { listCompetitions } from '@/api/competition'
import { searchUsers } from '@/api/user'

const route = useRoute()
const router = useRouter()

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
  member_ids: [
    { required: true, type: 'array', min: 1, message: '至少添加 1 名队友', trigger: 'change' },
  ],
  teacher_ids: [
    { required: true, type: 'array', min: 1, message: '至少添加 1 名指导老师', trigger: 'change' },
  ],
}

// ---------- 比赛项目下拉 ----------
const competitions = ref([])
const selectedComp = computed(() =>
  competitions.value.find((c) => c.id === form.comp_id) || null,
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
    teacherOptions.value = await searchUsers({ role: 'teacher', keyword })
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
    ElMessage.success(`队伍「${data.team_name}」创建成功`)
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
  <el-card class="team-card" shadow="never">
    <div class="card-header">
      <div class="header-text">
        <h2 class="page-title">创建队伍</h2>
        <p class="page-desc">
          队长是你自己；拉至少 1 名队友和 1 名指导老师；选填比赛项目后人数上限以比赛设置为准
        </p>
      </div>
    </div>

    <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent>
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

      <el-form-item label="队友（至少 1 名，不含自己）" prop="member_ids">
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
        <div class="hint">只能搜索到已注册的同学；未注册的同学请先联系管理员发激活码注册</div>
      </el-form-item>

      <el-form-item label="指导老师（至少 1 名）" prop="teacher_ids">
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
          >
            <div class="comp-option">
              <span>{{ u.real_name }}（{{ u.username }}）</span>
              <span class="opt-meta">{{ u.academy || '' }}</span>
            </div>
          </el-option>
        </el-select>
      </el-form-item>

      <el-button
        class="submit-btn"
        type="primary"
        size="large"
        :loading="submitting"
        @click="handleSubmit"
      >
        创建队伍
      </el-button>
    </el-form>
  </el-card>
</template>

<style scoped>
.team-card {
  max-width: 720px;
  margin: 0 auto;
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
  width: 100%;
  margin-top: 6px;
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  letter-spacing: 6px;
  transition: opacity 0.2s;
}

.submit-btn:hover {
  opacity: 0.9;
}
</style>
