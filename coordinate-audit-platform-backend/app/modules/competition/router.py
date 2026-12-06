from fastapi import APIRouter

from app.core.deps import DB, AdminUser, CurrentUser
from app.modules.competition import service
from app.modules.competition_judge import service as judge_service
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
async def list_competitions(db: DB, user: CurrentUser):
    """比赛列表：管理员返回全部，其他角色只返回申报期内的开放比赛"""
    return await service.list_for_user(db, user.role)
