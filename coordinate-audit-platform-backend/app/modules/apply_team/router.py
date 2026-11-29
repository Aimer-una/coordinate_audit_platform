from fastapi import APIRouter

from app.core.deps import DB, CurrentUser
from app.modules.apply_team import service
from app.modules.apply_team.schemas import (
    MyTeamItem,
    TeamCreateRequest,
    TeamCreateResponse,
)

# 队伍相关：建队 / 我的队伍
router = APIRouter(prefix="/api/teams", tags=["申报队伍"])


@router.post("", response_model=TeamCreateResponse, status_code=201)
async def create_team(req: TeamCreateRequest, db: DB, user: CurrentUser):
    """学生创建队伍：拉队友（至少 1 名）和指导老师（至少 1 名），可关联申报的比赛项目"""
    return await service.create_team(db, user, req)


@router.get("/mine", response_model=list[MyTeamItem])
async def list_my_teams(db: DB, user: CurrentUser):
    """当前登录用户所属的全部队伍（队长/队员/指导老师身份都会返回）"""
    return await service.list_my_teams(db, user)
