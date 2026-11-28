import request from './request'

/** 账号密码登录，返回 { access_token, token_type, user } */
export const login = (data) => request.post('/users/login', data)

/** 获取当前登录用户信息 */
export const getMe = () => request.get('/users/me')

/** 自助注册：data: { user_no, real_name, activate_code, password, phone?, email? } */
export const register = (data) => request.post('/users/register', data)
