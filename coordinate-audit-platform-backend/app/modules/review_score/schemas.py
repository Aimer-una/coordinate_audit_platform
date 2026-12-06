from pydantic import BaseModel, Field


class ScoreInput(BaseModel):
    """一项指标的打分"""

    criterion_id: int
    score: float = Field(ge=0, le=1000)
    comment: str | None = Field(default=None, max_length=500, description="这一项的评语，选填")


class ScoreSetRequest(BaseModel):
    """提交一支队伍的全部分数（改分也是这个接口：更新原来的记录，不新增）"""

    scores: list[ScoreInput]


class CriterionScoreItem(BaseModel):
    """评审页上的一个打分行：指标 + 这位评委给它打的分数"""

    criterion_id: int
    criterion_name: str
    criterion_desc: str | None
    score_max: float
    sort: int
    score: float | None = None
    comment: str | None = None


class ReviewFileItem(BaseModel):
    """评审页上能下载的一份申报材料"""

    attachment_id: int
    file_name: str
    file_type: str | None = None


class ReviewTeamItem(BaseModel):
    """评审页上的一支队伍：成员、申报材料、每项指标的分数"""

    team_id: int
    team_name: str
    members: list[dict]
    shenbao: ReviewFileItem | None = None
    zuozheng: list[ReviewFileItem] = []
    criteria: list[CriterionScoreItem]
    # 每一项都打了分才算已评；total 是各项分数之和
    is_scored: bool = False
    total: float | None = None


class CompetitionReviewResponse(BaseModel):
    """某场比赛的评审页数据"""

    comp_id: int
    comp_name: str
    phase: str
    review_start: str | None = None
    review_end: str | None = None
    can_score: bool = False
    lock_reason: str = ""
    teams: list[ReviewTeamItem]


class JudgeTotalItem(BaseModel):
    """某位评委对某支队伍的总分（只有管理员能看到明细）"""

    judge_user_id: int
    judge_name: str
    # 每项指标都打了才有总分；一项都没打或者打了一部分都是 None
    total: float | None = None
    scored: bool = False


class RankingTeamItem(BaseModel):
    """排行榜上的一支队伍"""

    team_id: int
    team_name: str
    members: list[dict]
    # 并列名次：分数相同名次相同，下一个名次顺延；没有评委打完分的不排名
    rank: int | None = None
    # 最终分数：各评委总分（每项都打了的才算）的平均值，保留两位小数
    final_score: float | None = None
    judge_count: int = 0
    scored_count: int = 0
    judge_scores: list[JudgeTotalItem] = []


class CompetitionRankingResponse(BaseModel):
    """某场比赛的排行榜"""

    comp_id: int
    comp_name: str
    phase: str
    # 评审是否已经结束（过了评审截止时间，或被管理员关闭）
    finished: bool = False
    review_start: str | None = None
    review_end: str | None = None
    # 各项满分之和
    total_max: float = 0
    judge_count: int = 0
    criteria: list[CriterionScoreItem] = []
    teams: list[RankingTeamItem] = []
