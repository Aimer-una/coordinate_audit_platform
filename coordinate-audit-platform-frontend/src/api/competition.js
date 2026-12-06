import request from './request'

/** 管理员创建比赛项目 */
export const createCompetition = (data) => request.post('/competitions', data)

/** 管理员修改比赛项目：草稿全可改；已发布只传四个时间 */
export const updateCompetition = (id, data) => request.put(`/competitions/${id}`, data)

/** 某场比赛的评委名单 */
export const listCompetitionJudges = (compId) => request.get(`/competitions/${compId}/judges`)

/** 设置某场比赛的评委：judge_ids 是完整名单 */
export const setCompetitionJudges = (compId, judgeIds) =>
  request.put(`/competitions/${compId}/judges`, { judge_ids: judgeIds })

/** 我当评委的比赛（老师端「我的评审」） */
export const listJudgingCompetitions = () => request.get('/competitions/judging')

/** 某场比赛的评分指标 */
export const listCompetitionCriteria = (compId) => request.get(`/competitions/${compId}/criteria`)

/** 设置某场比赛的评分指标：items 是完整列表，顺序即显示顺序 */
export const setCompetitionCriteria = (compId, items) =>
  request.put(`/competitions/${compId}/criteria`, { items })

/** 某场比赛的评审页数据：队伍、评分指标、我打的分数、能不能打分 */
export const getCompetitionReview = (compId) => request.get(`/competitions/${compId}/review`)

/** 评委提交 / 修改一支队伍的评分 */
export const submitTeamScores = (compId, teamId, scores) =>
  request.put(`/competitions/${compId}/teams/${teamId}/scores`, { scores })

/** 比赛列表：管理员返回全部，学生只返回申报期内的开放比赛 */
export const listCompetitions = () => request.get('/competitions')
