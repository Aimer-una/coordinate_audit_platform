import request from './request'

/** 账号密码登录，返回 { access_token, token_type, user } */
export const login = (data) => request.post('/users/login', data)

/** 获取当前登录用户信息 */
export const getMe = () => request.get('/users/me')

/** 自助注册：data: { user_no, real_name, activate_code, password, phone?, email? } */
export const register = (data) => request.post('/users/register', data)

/** 按角色 + 关键字搜索用户（组队时拉队友/指导老师用），params: { role, keyword, comp_id? }；搜老师带 comp_id 时结果里的 is_judge 表示该比赛的评委 */
export const searchUsers = (params) => request.get('/users/search', { params })

/** 申请密码重置验证码：data: { username, email }，响应为模糊提示 */
export const sendForgotPasswordCode = (data) => request.post('/users/forgot-password/send', data)

/** 凭验证码重置密码：data: { username, code, new_password } */
export const resetForgotPassword = (data) => request.post('/users/forgot-password/reset', data)
