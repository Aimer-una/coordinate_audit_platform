import request from './request'
import { downloadWithAuth } from './application'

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

/** 比赛列表：管理员返回全部，学生只返回申报期内的开放比赛；
 *  finishedOnly=true 时只返回评审已结束的比赛（「比赛排名」入口页用） */
/** 传 paging = { page, page_size } 时按页返回；不传则返回全部。
 *  extra = { phase } 时只看这个阶段（报名中 / 评审中 / 待评审 / 未开始） */
export const listCompetitions = (finishedOnly = false, paging, extra) =>
  request.get('/competitions', { params: { finished_only: finishedOnly, ...paging, ...extra } })

/** 评审已结束的比赛（「比赛排名」入口页） */
export const listFinishedCompetitions = (paging) => listCompetitions(true, paging)

/** 某场比赛的排行榜：管理员随时可看，其他角色要等评审结束 */
export const getCompetitionRanking = (compId) => request.get(`/competitions/${compId}/ranking`)

/** 把某场比赛的排行榜导出成 Excel；权限和查看排名一样 */
export const downloadRankingExcel = (compId, compName) =>
  downloadWithAuth(`/api/competitions/${compId}/ranking/export`, `${compName}-比赛排名.xlsx`)
