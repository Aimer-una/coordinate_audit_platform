from datetime import datetime

from pydantic import BaseModel


class JudgeItem(BaseModel):
    """一位评委"""

    user_id: int
    username: str
    real_name: str
    academy: str | None = None


class CompetitionJudgesResponse(BaseModel):
    """某场比赛的评委名单"""

    comp_id: int
    judges: list[JudgeItem]
    # 当前用户能不能改名单（管理员 + 评审还没开始）；不能改时 lock_reason 说明原因
    can_edit: bool = False
    lock_reason: str = ""


class JudgingCompetitionItem(BaseModel):
    """「我的评审」里的一行：比赛信息 + 评委数 + 已提交申报的队伍数"""

    comp_id: int
    comp_name: str
    start_time: datetime | None
    end_time: datetime | None
    review_start: datetime | None
    review_end: datetime | None
    # 当前阶段（后端按时间现算）
    phase: str
    judge_count: int
    team_count: int


class CompetitionJudgeSetRequest(BaseModel):
    """设置某场比赛的评委：传完整名单，和原名单比较后增删"""

    judge_ids: list[int]
