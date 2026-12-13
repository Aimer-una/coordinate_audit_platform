<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  addRosterMember,
  deleteRosterMember,
  downloadRosterImportErrors,
  downloadRosterTemplate,
  genActivateCode,
  getAcademies,
  importRosterExcel,
  listRoster,
  updateRosterMember,
} from '@/api/roster'

// ---------- 学院下拉（数据源来自后端，和后端校验共用一份列表） ----------
const academies = ref([])

// ---------- 列表查询 ----------
const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({
  page: 1,
  page_size: 10,
  user_type: '', // 空串表示全部
  keyword: '',
})

const TYPE_LABELS = { student: '学生', teacher: '教师' }
const CODE_STATUS = {
  none: { label: '未生成', type: 'info' },
  active: { label: '有效', type: 'success' },
  expired: { label: '已过期', type: 'danger' },
  activated: { label: '已激活', type: 'success' },
}

// 后端返回 ISO 时间串（2026-11-28T15:00:00），转成可读形式
const formatTime = (v) => (v ? v.replace('T', ' ').slice(0, 19) : '')

async function fetchList() {
  loading.value = true
  try {
    const data = await listRoster({
      page: query.page,
      page_size: query.page_size,
      user_type: query.user_type || undefined,
      keyword: query.keyword || undefined,
    })
    items.value = data.items
    total.value = data.total
  } catch {
    // 错误提示已在 axios 拦截器里弹出
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  query.page = 1
  fetchList()
}

function handleReset() {
  query.user_type = ''
  query.keyword = ''
  handleSearch()
}

function handlePageChange(page) {
  query.page = page
  fetchList()
}

function handleSizeChange(size) {
  query.page_size = size
  query.page = 1
  fetchList()
}

// ---------- 新增 / 修改成员（共用一个弹窗） ----------
const addDialogVisible = ref(false)
// null 表示新增，否则是正在修改的成员 id
const editingId = ref(null)
const submitting = ref(false)
const addFormRef = ref()
const addForm = reactive({ user_no: '', user_type: 'student', real_name: '', academy: '', grade_year: '', class_name: '' })

const addRules = {
  user_no: [{ required: true, message: '请输入学号/工号', trigger: 'blur' }],
  user_type: [{ required: true, message: '请选择用户类型', trigger: 'change' }],
  real_name: [{ required: true, message: '请输入真实姓名', trigger: 'blur' }],
  academy: [{ required: true, message: '请选择学院', trigger: 'change' }],
  // 学生的届和班级必填（教师不填）；届还必须是 4 位数字的年份。和 Excel 导入是同样的规则
  grade_year: [
    { validator: requiredForStudent('请填写届'), trigger: 'blur' },
    { pattern: /^\d{4}$/, message: '届只能填 4 位数字的年份，如 2026', trigger: 'blur' },
  ],
  class_name: [{ validator: requiredForStudent('请填写班级'), trigger: 'blur' }],
}

// 「用户类型」选学生时，这个输入框不能为空；选教师时输入框不显示，也不用校验
function requiredForStudent(message) {
  return (rule, value, callback) => {
    if (addForm.user_type === 'student' && !(value || '').trim()) {
      callback(new Error(message))
    } else {
      callback()
    }
  }
}

function openAddDialog() {
  editingId.value = null
  Object.assign(addForm, {
    user_no: '',
    user_type: 'student',
    real_name: '',
    academy: '',
    grade_year: '',
    class_name: '',
  })
  addDialogVisible.value = true
}

function openEditDialog(row) {
  editingId.value = row.id
  Object.assign(addForm, {
    user_no: row.user_no,
    user_type: row.user_type,
    real_name: row.real_name,
    academy: row.academy || '',
    grade_year: row.grade_year || '',
    class_name: row.class_name || '',
  })
  addDialogVisible.value = true
}

async function submitAdd() {
  await addFormRef.value.validate()
  submitting.value = true
  try {
    const data = {
      ...addForm,
      academy: addForm.academy || null,
      // 届和班级只有学生用；教师不填
      grade_year: addForm.user_type === 'student' ? addForm.grade_year.trim() || null : null,
      class_name: addForm.user_type === 'student' ? addForm.class_name.trim() || null : null,
    }
    if (editingId.value === null) {
      await addRosterMember(data)
      ElMessage.success('添加成功')
    } else {
      await updateRosterMember(editingId.value, data)
      ElMessage.success('修改成功')
    }
    addDialogVisible.value = false
    fetchList()
  } catch {
    // 409（学号已存在）等错误提示已在拦截器里弹出
  } finally {
    submitting.value = false
  }
}

// ---------- 删除成员 ----------
async function handleDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定从名单中删除「${row.real_name}（${row.user_no}）」？删除后此人将无法注册，需要时可以重新添加。`,
      '删除名单成员',
      { confirmButtonText: '删除', cancelButtonText: '取消', confirmButtonClass: 'el-button--danger' },
    )
  } catch {
    return // 用户点了取消
  }
  try {
    await deleteRosterMember(row.id)
    ElMessage.success('已删除')
    // 删掉了当前页最后一条时往前翻一页
    if (items.value.length === 1 && query.page > 1) query.page -= 1
    fetchList()
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

// ---------- 生成激活码 ----------
const codeDialogVisible = ref(false)
const codeInfo = reactive({ code: '', realName: '', userNo: '', expireTime: '' })

async function handleGenCode(row) {
  try {
    await ElMessageBox.confirm(
      `确认为「${row.real_name}（${row.user_no}）」生成激活码？` +
        (row.code_status === 'none' ? '' : '该成员已有激活码，重新生成会使旧码立即失效。'),
      '生成激活码',
      { confirmButtonText: '生成', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return // 用户点了取消
  }
  try {
    const data = await genActivateCode(row.id)
    codeInfo.code = data.code
    codeInfo.realName = row.real_name
    codeInfo.userNo = row.user_no
    codeInfo.expireTime = formatTime(data.expire_time)
    codeDialogVisible.value = true
    fetchList() // 刷新列表里的激活码状态列
  } catch {
    // 错误提示已在拦截器里弹出
  }
}

async function copyCode() {
  try {
    await navigator.clipboard.writeText(codeInfo.code)
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.warning('复制失败，请手动选中复制')
  }
}

// ---------- Excel 导入 ----------
const importDialogVisible = ref(false)
const importFile = ref(null) // 选中的文件
const importing = ref(false)
const importResult = ref(null) // 后端返回的导入结果
const listOutdated = ref(false) // 这次导入新增了人，列表还没刷新成功

function handleDownloadTemplate() {
  downloadRosterTemplate()
}

// el-upload 选好文件时调用；uploadFile.raw 才是真正的 File 对象
function handleImportFileChange(uploadFile) {
  importFile.value = uploadFile.raw
  importResult.value = null
}

// 关闭弹窗：清空内容，下次打开是干净的状态；如果列表还没刷新成功，在这里补一次
function resetImport() {
  importFile.value = null
  importResult.value = null
  if (listOutdated.value) refreshListAfterImport()
}

// 导入新增了人以后刷新列表。弹窗还开着，这次刷新用户看不到，关闭弹窗时列表已经是最新的
async function refreshListAfterImport() {
  try {
    await fetchList()
    listOutdated.value = false
  } catch {
    // 失败了就保持「待刷新」，关闭弹窗时再试一次（错误提示已在拦截器里弹出）
  }
}

// 把填错的那几行下载成 Excel
const errorDownloading = ref(false)

async function handleDownloadErrors() {
  errorDownloading.value = true
  try {
    await downloadRosterImportErrors(importFile.value)
  } catch (e) {
    ElMessage.error(e.message || '下载失败，请稍后重试')
  } finally {
    errorDownloading.value = false
  }
}

// 当前列表是不是处在「看不到新导入的人」的状态
const listFiltered = computed(() => Boolean(query.keyword || query.user_type || query.page > 1))

// 导入后想看新导入的人：清空搜索和筛选，回到第 1 页
function showAllAfterImport() {
  query.user_type = ''
  query.keyword = ''
  query.page = 1
  importDialogVisible.value = false
  fetchList()
}

async function handleImport() {
  importing.value = true
  try {
    importResult.value = await importRosterExcel(importFile.value)
    // 有新增就刷新列表（填错的行不影响其他行导入）
    if (importResult.value.imported > 0) {
      listOutdated.value = true
      await refreshListAfterImport()
    }
  } catch {
    // 400（不是模板 / 文件打不开）等错误提示已在拦截器里弹出
  } finally {
    importing.value = false
  }
}

onMounted(async () => {
  fetchList()
  try {
    const data = await getAcademies()
    academies.value = data.academies
  } catch {
    // 错误提示已在拦截器里弹出
  }
})
</script>

<template>
  <el-card class="roster-card" shadow="never">
    <!-- 页头：标题说明 + 新增入口 -->
    <div class="card-header">
      <div class="header-text">
        <h2 class="page-title">校内人员名单</h2>
        <p class="page-desc">注册时按此名单核对学号与姓名，账号角色由名单中的用户类型决定</p>
      </div>
      <div class="header-actions">
        <el-button :icon="'Download'" @click="handleDownloadTemplate">下载模板</el-button>
        <el-button :icon="'Upload'" @click="importDialogVisible = true">导入 Excel</el-button>
        <el-button class="add-btn" type="primary" :icon="'Plus'" @click="openAddDialog">新增成员</el-button>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="toolbar">
      <el-form inline @submit.prevent>
        <el-form-item label="用户类型">
          <el-select v-model="query.user_type" style="width: 120px" @change="handleSearch">
            <el-option label="全部" value="" />
            <el-option label="学生" value="student" />
            <el-option label="教师" value="teacher" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="query.keyword"
            placeholder="学号/工号 或 姓名"
            clearable
            style="width: 200px"
            @keyup.enter="handleSearch"
            @clear="handleSearch"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="'Search'" @click="handleSearch">搜索</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-form-item>
      </el-form>
    </div>

    <!-- 列表 -->
    <el-table v-loading="loading" :data="items" stripe>
      <el-table-column prop="user_no" label="学号/工号" width="160" />
      <el-table-column prop="real_name" label="姓名" width="120" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">
          <el-tag :type="row.user_type === 'student' ? 'primary' : 'success'">
            {{ TYPE_LABELS[row.user_type] || row.user_type }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="学院" min-width="140">
        <template #default="{ row }">{{ row.academy || '-' }}</template>
      </el-table-column>
      <el-table-column label="届" width="90">
        <template #default="{ row }">{{ row.user_type === 'student' ? row.grade_year || '-' : '-' }}</template>
      </el-table-column>
      <el-table-column label="班级" width="120">
        <template #default="{ row }">{{ row.user_type === 'student' ? row.class_name || '-' : '-' }}</template>
      </el-table-column>
      <el-table-column label="激活码" min-width="180">
        <template #default="{ row }">
          <el-tag :type="CODE_STATUS[row.code_status].type">
            {{ CODE_STATUS[row.code_status].label }}
          </el-tag>
          <div v-if="row.code_status === 'active'" class="expire-text">
            有效期至 {{ formatTime(row.activate_expire_time) }}
          </div>
        </template>
      </el-table-column>
      <el-table-column label="添加时间" width="170">
        <template #default="{ row }">{{ formatTime(row.create_time) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="240" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            :disabled="row.code_status === 'activated'"
            @click="handleGenCode(row)"
          >
            {{ { none: '生成激活码', activated: '已激活' }[row.code_status] || '重新生成' }}
          </el-button>
          <!-- 已激活的人账号已经建好，改名单也不会同步到账号，所以不允许改和删 -->
          <el-tooltip
            :disabled="row.code_status !== 'activated'"
            content="已注册账号，名单不能再修改或删除"
            placement="top"
          >
            <span class="locked-actions">
              <el-button
                link
                type="primary"
                :disabled="row.code_status === 'activated'"
                @click="openEditDialog(row)"
              >
                修改
              </el-button>
              <el-button
                link
                type="danger"
                :disabled="row.code_status === 'activated'"
                @click="handleDelete(row)"
              >
                删除
              </el-button>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页 -->
    <div class="pagination">
      <el-pagination
        v-model:current-page="query.page"
        :total="total"
        :page-size="query.page_size"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        @current-change="handlePageChange"
        @size-change="handleSizeChange"
      />
    </div>
  </el-card>

  <!-- 新增成员对话框 -->
  <el-dialog
    v-model="addDialogVisible"
    :title="editingId === null ? '新增名单成员' : '修改名单成员'"
    width="460px"
  >
    <el-form
      ref="addFormRef"
      :model="addForm"
      :rules="addRules"
      label-width="90px"
      @submit.prevent
    >
      <el-form-item label="学号/工号" prop="user_no">
        <el-input v-model="addForm.user_no" placeholder="注册时将按此账号核对" />
      </el-form-item>
      <el-form-item label="用户类型" prop="user_type">
        <el-radio-group v-model="addForm.user_type">
          <el-radio value="student">学生</el-radio>
          <el-radio value="teacher">教师</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="真实姓名" prop="real_name">
        <el-input v-model="addForm.real_name" placeholder="注册时将按此核对姓名" />
      </el-form-item>
      <el-form-item label="学院">
        <el-select
          v-model="addForm.academy"
          placeholder="请选择学院（注册时自动带到账号）"
          clearable
          style="width: 100%"
        >
          <el-option v-for="a in academies" :key="a" :label="a" :value="a" />
        </el-select>
      </el-form-item>
      <!-- 届和班级只有学生需要填，选「教师」时不显示 -->
      <template v-if="addForm.user_type === 'student'">
        <el-form-item label="届" prop="grade_year">
          <el-input v-model="addForm.grade_year" maxlength="10" clearable placeholder="如 2026" />
        </el-form-item>
        <el-form-item label="班级" prop="class_name">
          <el-input v-model="addForm.class_name" maxlength="50" placeholder="如 软件1班" />
        </el-form-item>
      </template>
    </el-form>
    <template #footer>
      <el-button @click="addDialogVisible = false">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submitAdd">
        {{ editingId === null ? '确定' : '保存' }}
      </el-button>
    </template>
  </el-dialog>

  <!-- 导入 Excel 对话框 -->
  <el-dialog v-model="importDialogVisible" title="从 Excel 导入名单" width="560px" @closed="resetImport">
    <ol class="import-steps">
      <li>先下载模板，把学校发的人员信息按模板的列填好（第一个工作表「名单」，从第 2 行开始一行一个人）。</li>
      <li>选择填好的文件，点「开始导入」。</li>
    </ol>
    <el-upload
      class="import-upload"
      drag
      accept=".xlsx"
      :auto-upload="false"
      :show-file-list="false"
      :on-change="handleImportFileChange"
    >
      <div class="upload-text">把文件拖到这里，或者<em>点击选择</em></div>
      <template #tip>
        <div class="upload-tip">只能用 .xlsx 格式，一次导入一个文件</div>
      </template>
    </el-upload>

    <div v-if="importFile" class="import-file">已选择：{{ importFile.name }}</div>

    <!-- 导入结果：全部成功时显示统计；有问题的行没导入，逐行列出原因，其余行已经导入 -->
    <div v-if="importResult" class="import-result">
      <template v-if="importResult.errors.length === 0">
        <el-alert type="success" :closable="false">
          <template #title>
            导入完成：Excel 里共 {{ importResult.total }} 人，新增 {{ importResult.imported }} 人，跳过
            {{ importResult.skipped }} 人（已经在名单里）
          </template>
        </el-alert>
      </template>
      <template v-else>
        <el-alert type="error" :closable="false">
          <template #title>
            Excel 里共 {{ importResult.total }} 人：新增 {{ importResult.imported }} 人，跳过
            {{ importResult.skipped }} 人（已经在名单里），另有 {{ importResult.errors.length }} 行填写有问题、没有导入。请按下面的提示修改后重新上传
          </template>
        </el-alert>
        <!-- 只把出错的行导出来：改这份小文件比在原文件里一行行找方便，改完直接重新上传 -->
        <el-button class="error-download" :icon="'Download'" :loading="errorDownloading" @click="handleDownloadErrors">
          下载出错的行（Excel）
        </el-button>
        <ul class="import-errors">
          <li v-for="e in importResult.errors" :key="e.row">
            <span class="error-row">第 {{ e.row }} 行</span>{{ e.reason }}
          </li>
        </ul>
      </template>
      <!-- 列表是按当前筛选条件查的：正在搜索 / 筛选类型 / 不在第 1 页时，新导入的人可能不在这一页里 -->
      <div v-if="importResult.imported > 0 && listFiltered" class="import-hint">
        新导入的人排在名单最前面，但当前列表有搜索或筛选条件，可能看不到他们。
        <el-button link type="primary" @click="showAllAfterImport">查看全部成员</el-button>
      </div>
    </div>

    <template #footer>
      <el-button @click="importDialogVisible = false">关闭</el-button>
      <el-button
        type="primary"
        :loading="importing"
        :disabled="!importFile"
        @click="handleImport"
      >
        开始导入
      </el-button>
    </template>
  </el-dialog>

  <!-- 激活码展示对话框 -->
  <el-dialog v-model="codeDialogVisible" title="激活码生成成功" width="420px">
    <el-alert
      type="warning"
      :closable="false"
      title="激活码明文只显示这一次，请立即复制并发送给本人，关闭后将无法再次查看"
    />
    <div class="code-box">
      <span class="code-text">{{ codeInfo.code }}</span>
      <el-button type="primary" size="small" :icon="'CopyDocument'" @click="copyCode">复制</el-button>
    </div>
    <div class="code-meta">
      请发给 {{ codeInfo.realName }}（{{ codeInfo.userNo }}），有效期至 {{ codeInfo.expireTime }}
    </div>
    <template #footer>
      <el-button type="primary" @click="codeDialogVisible = false">我已发给本人</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
/* 页头右边的几个按钮 */
.header-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

/* 导入弹窗 */
.import-steps {
  padding-left: 18px;
  margin: 0 0 14px;
  font-size: 13px;
  line-height: 1.9;
  color: #6b7280;
}

.import-upload {
  margin-bottom: 6px;
}

.upload-text {
  padding: 18px 0;
  font-size: 13px;
  color: #6b7280;
}

.upload-text em {
  color: #1d4ed8;
  font-style: normal;
}

.upload-tip {
  font-size: 12px;
  color: #9ca3af;
}

.import-file {
  margin: 6px 0 0;
  font-size: 13px;
  color: #6b7280;
}

.import-result {
  margin-top: 14px;
}

.import-hint {
  margin-top: 10px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

/* 出错行下载按钮：在提示下面左对齐 */
.error-download {
  margin-top: 10px;
}

.import-errors {
  max-height: 180px;
  padding: 10px 16px 10px 34px;
  margin: 10px 0 0;
  overflow-y: auto;
  font-size: 13px;
  line-height: 1.9;
  color: #ef4444;
  background: #fef2f2;
  border-radius: 10px;
}

.error-row {
  margin-right: 8px;
  font-weight: 600;
}

/* 名单页卡片与页头 */
.roster-card {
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
  display: flex;
  align-items: center;
  justify-content: space-between;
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

.add-btn {
  border: none;
  background: linear-gradient(135deg, #1d4ed8, #4f46e5);
  transition: opacity 0.2s;
}

.add-btn:hover {
  opacity: 0.9;
}

.toolbar {
  display: flex;
  align-items: center;
  padding: 14px 16px;
  margin-bottom: 16px;
  background: #f8fafc;
  border-radius: 12px;
}

:deep(.el-table th.el-table__cell) {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
}

.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

/* 置灰的按钮不响应鼠标事件，包一层 span 让提示能显示出来 */
.locked-actions {
  display: inline-flex;
}

.expire-text {
  margin-top: 2px;
  font-size: 12px;
  color: #909399;
}

.code-box {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin: 20px 0 8px;
}

.code-text {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 4px;
  font-family: Consolas, Menlo, monospace;
  user-select: all;
}

.code-meta {
  text-align: center;
  color: #909399;
  font-size: 13px;
}
</style>
