import request from './request'

/** 学生创建队伍：data: { team_name, comp_id?, member_ids, teacher_ids } */
export const createTeam = (data) => request.post('/teams', data)

/** 队长邀请队友/指导老师：data: { member_ids, teacher_ids }；对方收到消息，同意后才加入 */
export const inviteTeamMembers = (teamId, data) =>
  request.post(`/teams/${teamId}/invitations`, data)

/** 队长撤回一条还没处理的邀请；返回这支队伍的全部邀请记录 */
export const cancelInvitation = (teamId, messageId) =>
  request.delete(`/teams/${teamId}/invitations/${messageId}`)

/** 队长把某位成员移出队伍 */
export const removeTeamMember = (teamId, userId) =>
  request.delete(`/teams/${teamId}/members/${userId}`)

/** 退出队伍：任何人都能退；队长必须传接任的队友 id */
export const leaveTeam = (teamId, newLeaderUserId) =>
  request.post(`/teams/${teamId}/leave`, { new_leader_user_id: newLeaderUserId ?? null })

/** 队长解散队伍（只允许队伍里只剩队长一个人、且没提交过申报时） */
export const dissolveTeam = (teamId) => request.delete(`/teams/${teamId}`)

/** 当前登录用户所属的全部队伍（队长/队员/指导老师身份都会返回） */
/** 我的队伍。传 paging = { page, page_size } 时返回 { total, items } 的一页；不传则返回全部队伍的列表。
 *  status 可选：只看这个申报状态的队伍（draft / submitted / teacher_pass / teacher_reject） */
export const listMyTeams = (paging, status) => request.get('/teams/mine', { params: { ...paging, status: status || undefined } })

/** 指导老师：我指导的全部队伍，status 可选（draft/submitted/teacher_pass/teacher_reject） */
export const listTeacherTeams = (status) =>
  request.get('/teams/teaching', { params: status ? { status } : {} })

/** 指导老师：某支队伍的审核详情（成员/申报书/驳回理由） */
export const getReviewDetail = (teamId) => request.get(`/teams/${teamId}/review`)

/** 指导老师：查看队伍某位成员的个人信息（学号/学院/届/班级） */
export const getMemberDetail = (teamId, userId) => request.get(`/teams/${teamId}/members/${userId}`)

/** 指导老师：通过申报（submitted → teacher_pass） */
export const approveApplication = (teamId) => request.post(`/teams/${teamId}/review/approve`)

/** 指导老师：驳回申报（submitted → teacher_reject），驳回理由必填 */
export const rejectApplication = (teamId, rejectReason) =>
  request.post(`/teams/${teamId}/review/reject`, { reject_reason: rejectReason })

/** 队伍详情（队长/队友/指导老师都能看） */
export const getTeamDetail = (teamId) => request.get(`/teams/${teamId}`)

/** 队长给队伍绑定/更换比赛（队伍提交过申报后不能再换） */
export const setTeamCompetition = (teamId, compId) =>
  request.put(`/teams/${teamId}/competition`, { comp_id: compId })
