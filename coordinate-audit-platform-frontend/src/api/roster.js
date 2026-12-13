import { downloadWithAuth } from './application'
import { getToken } from '@/utils/auth'
import request from './request'

/** 分页查询校内人员名单，params: { page, page_size, user_type?, keyword? } */
export const listRoster = (params) => request.get('/roster', { params })

/** 添加学生/教师到名单，data: { user_no, user_type, real_name, academy?, grade_year?, class_name? } */
export const addRosterMember = (data) => request.post('/roster', data)

/** 修改名单成员（录入时填错了学号/姓名/类型/学院），data 和新增一样；已激活的不能改。届、班级要一起传（不填传 null） */
export const updateRosterMember = (id, data) => request.put(`/roster/${id}`, data)

/** 从名单里删除一个成员；已激活的不能删 */
export const deleteRosterMember = (id) => request.delete(`/roster/${id}`)

/** 为名单成员生成激活码，明文只在这一次响应里返回 */
export const genActivateCode = (id) => request.post(`/roster/${id}/activate-code`)

/** 下载名单导入模板（.xlsx） */
export const downloadRosterTemplate = () =>
  downloadWithAuth('/api/roster/template', '校内人员名单导入模板.xlsx')

/** 按模板导入名单（.xlsx）。返回 { total, imported, skipped, errors: [{ row, reason }] } */
export const importRosterExcel = (file) => {
  const form = new FormData()
  form.append('file', file)
  return request.post('/roster/import', form)
}

/** 下载导入时填错的那几行（.xlsx）：原内容 + 最后一列「错误原因」，改完可以直接重新上传 */
export const downloadRosterImportErrors = (file) => {
  const form = new FormData()
  form.append('file', file)
  return downloadWithAuth('/api/roster/import/errors', '名单导入出错的行.xlsx', {
    method: 'POST',
    body: form,
  })
}

/** 获取可选学院列表（新增成员对话框的下拉数据源） */
export const getAcademies = () => request.get('/roster/academies')
