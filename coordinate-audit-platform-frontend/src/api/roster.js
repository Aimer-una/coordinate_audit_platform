import request from './request'

/** 分页查询校内人员名单，params: { page, page_size, user_type?, keyword? } */
export const listRoster = (params) => request.get('/roster', { params })

/** 添加学生/教师到名单，data: { user_no, user_type, real_name, academy? } */
export const addRosterMember = (data) => request.post('/roster', data)

/** 修改名单成员（录入时填错了学号/姓名/类型/学院），data 和新增一样；已激活的不能改 */
export const updateRosterMember = (id, data) => request.put(`/roster/${id}`, data)

/** 从名单里删除一个成员；已激活的不能删 */
export const deleteRosterMember = (id) => request.delete(`/roster/${id}`)

/** 为名单成员生成激活码，明文只在这一次响应里返回 */
export const genActivateCode = (id) => request.post(`/roster/${id}/activate-code`)

/** 获取可选学院列表（新增成员对话框的下拉数据源） */
export const getAcademies = () => request.get('/roster/academies')
