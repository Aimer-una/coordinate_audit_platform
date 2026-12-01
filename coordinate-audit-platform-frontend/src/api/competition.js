import request from './request'

/** 管理员创建比赛项目 */
export const createCompetition = (data) => request.post('/competitions', data)

/** 比赛列表：管理员返回全部，学生只返回申报期内的开放比赛 */
export const listCompetitions = () => request.get('/competitions')
