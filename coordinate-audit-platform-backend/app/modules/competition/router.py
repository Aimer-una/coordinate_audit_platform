from fastapi import APIRouter

from app.core.deps import DB, AdminUser, CurrentUser
from app.modules.competition import service
from app.modules.competition.schemas import (
    CompetitionCreateRequest,
    CompetitionItem,
    CompetitionListResponse,
)

router = APIRouter(prefix="/api/competitions", tags=["竞赛管理"])


@router.post("", response_model=CompetitionItem, status_code=201)
async def create_competition(req: CompetitionCreateRequest, db: DB, admin: AdminUser):
    """管理员创建比赛项目（可设置每队最多队友数、最多指导老师数）"""
    return await service.create_competition(db, req, admin.id)


@router.get("", response_model=CompetitionListResponse)
async def list_competitions(db: DB, user: CurrentUser):
    """比赛列表：管理员返回全部，其他角色只返回申报期内的开放比赛"""
    return await service.list_for_user(db, user.role)
