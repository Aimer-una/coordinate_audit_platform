from typing import Literal
from fastapi import APIRouter, Query

from app.core.deps import DB, AdminUser, CurrentUser
from app.modules.competition import service
from app.modules.competition_judge import service as judge_service
from app.modules.review_criterion import service as criterion_service
from app.modules.review_score import service as score_service
from app.modules.review_score.schemas import (
    CompetitionRankingResponse,
    CompetitionReviewResponse,
    ReviewTeamItem,
    ScoreSetRequest,
)
from app.modules.review_criterion.schemas import (
    CompetitionCriteriaResponse,
    CompetitionCriteriaSetRequest,
)
from app.modules.competition_judge.schemas import (
    CompetitionJudgeSetRequest,
    CompetitionJudgesResponse,
    JudgingCompetitionItem,
)
from app.modules.competition.schemas import (
    CompetitionCreateRequest,
    CompetitionItem,
    CompetitionListResponse,
    CompetitionUpdateRequest,
)

router = APIRouter(prefix="/api/competitions", tags=["竞赛管理"])


@router.post("", response_model=CompetitionItem, status_code=201)
async def create_competition(req: CompetitionCreateRequest, db: DB, admin: AdminUser):
    """管理员创建比赛项目（可设置每队最多队友数、最多指导老师数）"""
    return await service.create_competition(db, req, admin.id)


@router.put("/{comp_id}", response_model=CompetitionItem)
async def update_competition(
    comp_id: int, req: CompetitionUpdateRequest, db: DB, admin: AdminUser
):
    """管理员修改比赛项目：草稿全可改；已发布只能改起止时间（已开始的开始时间锁定）"""
    return await service.update_competition(db, comp_id, req, admin.id)


@router.get("/{comp_id}/criteria", response_model=CompetitionCriteriaResponse)
async def list_criteria(comp_id: int, db: DB, user: CurrentUser):
    """某场比赛的评分指标（评委打分页、老师端查看标准都用它）"""
    return await criterion_service.list_criteria(db, comp_id, user)


@router.put("/{comp_id}/criteria", response_model=CompetitionCriteriaResponse)
async def set_criteria(comp_id: int, req: CompetitionCriteriaSetRequest, db: DB, admin: AdminUser):
    """管理员设置某场比赛的评分指标：传完整列表；有评委打过分之后锁定"""
    return await criterion_service.set_criteria(db, comp_id, req.items, admin)


@router.get("/{comp_id}/review", response_model=CompetitionReviewResponse)
async def get_review(comp_id: int, db: DB, user: CurrentUser):
    """某场比赛的评审页数据：队伍、评分指标、我打的分数、现在能不能打分（非评委只能查看）"""
    return await score_service.get_review(db, user, comp_id)


@router.put("/{comp_id}/teams/{team_id}/scores", response_model=ReviewTeamItem)
async def set_scores(comp_id: int, team_id: int, req: ScoreSetRequest, db: DB, user: CurrentUser):
    """评委提交 / 修改一支队伍的评分：只在评审时间窗口内，每项指标都要打分"""
    return await score_service.set_scores(db, user, comp_id, team_id, req.scores)


@router.get("/{comp_id}/ranking", response_model=CompetitionRankingResponse)
async def get_ranking(comp_id: int, db: DB, user: CurrentUser):
    """某场比赛的排行榜：管理员随时可看；其他角色要等评审结束"""
    return await score_service.get_ranking(db, user, comp_id)


@router.get("/{comp_id}/ranking/export")
async def export_ranking(comp_id: int, db: DB, user: CurrentUser):
    """把某场比赛的排行榜导出成 Excel（xlsx）。权限和查看排名一样"""
    return await score_service.export_ranking(db, user, comp_id)


@router.get("/judging", response_model=list[JudgingCompetitionItem])
async def list_judging(db: DB, user: CurrentUser):
    """我当评委的比赛（老师端「我的评审」）。固定路径，必须排在 /{comp_id}/... 之前"""
    return await judge_service.list_judging(db, user)


@router.get("/{comp_id}/judges", response_model=CompetitionJudgesResponse)
async def list_judges(comp_id: int, db: DB, user: CurrentUser):
    """某场比赛的评委名单（学生选指导老师时也用它判断哪些老师不能选）"""
    return await judge_service.list_judges(db, comp_id, user)


@router.put("/{comp_id}/judges", response_model=CompetitionJudgesResponse)
async def set_judges(comp_id: int, req: CompetitionJudgeSetRequest, db: DB, admin: AdminUser):
    """管理员设置某场比赛的评委：从教师里选；该比赛队伍的指导老师不能当评委；评审开始后锁定"""
    return await judge_service.set_judges(db, comp_id, req.judge_ids, admin)


@router.get("", response_model=CompetitionListResponse)
async def list_competitions(
    db: DB,
    user: CurrentUser,
    finished_only: bool = False,
    page: int | None = Query(None, ge=1, description="页码；不传则返回全部"),
    page_size: int = Query(10, ge=1, le=100, description="每页条数"),
    phase: Literal["报名中", "评审中", "待评审", "未开始"] | None = Query(
        None, description="只看这个阶段；不传为全部"
    ),
):
    """比赛列表：管理员返回全部，其他角色只返回申报期内的开放比赛；
    finished_only=true 时只返回评审已结束的比赛（「比赛排名」入口页用）；
    传 page 时按页返回"""
    return await service.list_for_user(db, user, finished_only, page, page_size, phase)
