from fastapi import APIRouter

from app.core.deps import DB, CurrentUser
from app.modules.apply_team import service
from app.modules.apply_team.schemas import TeamCreateRequest, TeamCreateResponse

router = APIRouter(prefix="/api/teams", tags=["申报队伍"])


@router.post("", response_model=TeamCreateResponse, status_code=201)
async def create_team(req: TeamCreateRequest, db: DB, user: CurrentUser):
    """学生创建队伍：拉队友（至少 1 名）和指导老师（至少 1 名），可关联申报的比赛项目"""
    return await service.create_team(db, user, req)
