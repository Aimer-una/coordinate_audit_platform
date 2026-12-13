from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.message.schemas import TeamInviteItem


class TeamCreateRequest(BaseModel):
    """学生创建队伍的请求体"""

    team_name: str = Field(min_length=1, max_length=100, description="队伍名称")
    comp_id: int | None = Field(default=None, description="申报的比赛项目 id，选填")
    # 建队时队伍里只有队长；这里的队友/老师收到邀请，同意后才加入队伍，所以可以为空
    member_ids: list[int] = Field(default_factory=list, max_length=50, description="要邀请的队友用户 id（不含队长自己）")
    teacher_ids: list[int] = Field(default_factory=list, max_length=10, description="要邀请的指导老师用户 id")


class TeamMemberItem(BaseModel):
    """队伍成员（含队长/队友/指导老师）"""

    user_id: int
    real_name: str
    # leader 队长 / member 队友 / teacher 指导老师
    member_role: str


class TeamCreateResponse(BaseModel):
    """创建队伍的响应"""

    id: int
    team_name: str
    comp_id: int | None
    apply_status: str
    members: list[TeamMemberItem]


class MyTeamMemberItem(BaseModel):
    """我的队伍-成员条目"""

    user_id: int
    real_name: str
    member_role: str


class MyTeamItem(BaseModel):
    """我的队伍：所属队伍 + 我的身份 + 成员名单 + 关联比赛信息"""

    id: int
    team_name: str
    apply_status: str
    my_role: str
    comp_id: int | None
    comp_name: str | None
    comp_phase: str | None
    # 被指导老师驳回时的理由（只有 apply_status 为 teacher_reject 时有值）
    reject_reason: str | None = None
    # 比赛评审结束后这支队伍的最终分数（各评委总分取平均）；评审没结束时为 None
    final_score: float | None = None
    members: list[MyTeamMemberItem]


class MyTeamPageResponse(BaseModel):
    """我的队伍（分页）：total 是我所属的队伍总数，items 是当前这一页"""

    total: int
    items: list[MyTeamItem]


class TeamEventItem(BaseModel):
    """队伍动态里的一条：某人退出 / 被移出 / 队长转让。文字由后端按队伍视角拼好"""

    event_type: str  # team_left 退出（含队长转让）/ team_kicked 被移出
    text: str
    create_time: datetime


class TeamDetail(MyTeamItem):
    """队伍详情：在「我的队伍」条目基础上多了创建时间和能否更换比赛"""

    create_time: datetime
    # 队长发出的邀请：pending 待确认 / accepted 已同意 / rejected 已拒绝
    invitations: list[TeamInviteItem] = []
    # 队伍动态：发生过的事（按时间倒序）。和邀请记录的区别：那边是每个人当前的状态
    events: list[TeamEventItem] = []
    # 只有队长、且队伍还没提交过申报（draft）时才能绑定/更换比赛
    can_change_comp: bool


class TeamLeaveRequest(BaseModel):
    """退出队伍的请求体：队长退出时必须带接任的队友"""

    new_leader_user_id: int | None = Field(default=None, description="接任队长的队友用户 id（队长退出时必填）")


class TeamCompetitionRequest(BaseModel):
    """队长给队伍绑定/更换比赛的请求体"""

    comp_id: int = Field(description="要关联的比赛项目 id")


class ApplicationShenbaoItem(BaseModel):
    """当前申报书（最新版本下 tag=申报书 的有效附件）"""

    attachment_id: int
    file_name: str
    file_size: int
    version_no: str
    create_time: datetime


class ApplicationZuozhengItem(BaseModel):
    """佐证材料条目（当前版本下 tag=佐证材料 的有效附件）"""

    attachment_id: int
    file_name: str
    file_size: int
    file_type: str
    create_time: datetime


class ApplicationTeamItem(BaseModel):
    """申报页-队伍信息（含我的身份与成员名单）"""

    id: int
    team_name: str
    apply_status: str
    my_role: str
    my_user_id: int
    reject_reason: str | None = None
    members: list[MyTeamMemberItem]


class ApplicationView(BaseModel):
    """比赛申报页聚合视图：比赛信息 + 我的队伍 + 当前申报书 + 佐证材料"""

    comp_id: int
    comp_name: str
    comp_phase: str
    team: ApplicationTeamItem | None
    shenbao: ApplicationShenbaoItem | None
    zuozheng: list[ApplicationZuozhengItem]


class TeacherTeamShenbaoItem(BaseModel):
    """老师视角-队伍当前申报书"""

    attachment_id: int
    file_name: str
    file_size: int
    version_no: str


class TeacherVersionFileItem(BaseModel):
    """版本历史中的附件条目（文件记录永不删除，老师都能下载）"""

    attachment_id: int
    file_name: str
    file_size: int
    file_type: str
    tag: str | None


class TeacherVersionHistoryItem(BaseModel):
    """老师视角-队伍的历史版本（每次提交申报 / 移除佐证材料都会产生一个版本）"""

    version_id: int
    version_no: str
    remark: str | None
    create_time: datetime
    is_latest: int
    # active = 当前提交中的版本；archived = 已封存（被替换或材料被移除），文件保留可追溯
    status: str
    files: list[TeacherVersionFileItem]


class TeacherTeamItem(BaseModel):
    """指导老师视角的队伍（含审核所需信息）"""

    id: int
    team_name: str
    apply_status: str
    reject_reason: str | None
    comp_id: int
    comp_name: str
    comp_phase: str
    members: list[MyTeamMemberItem]
    shenbao: TeacherTeamShenbaoItem | None
    zuozheng: list[ApplicationZuozhengItem] = []
    versions: list[TeacherVersionHistoryItem] = []
    create_time: datetime


class MemberDetailItem(BaseModel):
    """成员个人信息（老师端 / 学生端点开成员时查看）"""

    user_id: int
    username: str
    real_name: str
    member_role: str
    academy: str | None = None
    grade_year: str | None = None
    class_name: str | None = None
    phone: str | None = None
    email: str | None = None


class ReviewRejectRequest(BaseModel):
    """驳回申报的请求体：驳回理由必填"""

    reject_reason: str = Field(min_length=1, max_length=500, description="导师驳回理由")
