from pydantic import BaseModel, Field


class TeamCreateRequest(BaseModel):
    """学生创建队伍的请求体"""

    team_name: str = Field(min_length=1, max_length=100, description="队伍名称")
    comp_id: int | None = Field(default=None, description="申报的比赛项目 id，选填")
    member_ids: list[int] = Field(min_length=1, description="队友用户 id 列表（不含队长自己）")
    teacher_ids: list[int] = Field(min_length=1, description="指导老师用户 id 列表")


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
    members: list[MyTeamMemberItem]
