from fastapi import APIRouter, UploadFile

from app.core.deps import DB, CurrentUser
from app.modules.apply_team import service
from app.modules.apply_team.schemas import (
    ApplicationView,
    MyTeamItem,
    TeamCreateRequest,
    TeamCreateResponse,
)

# 队伍相关：建队 / 我的队伍 / 申报书生命周期
router = APIRouter(prefix="/api/teams", tags=["申报队伍"])


@router.post("", response_model=TeamCreateResponse, status_code=201)
async def create_team(req: TeamCreateRequest, db: DB, user: CurrentUser):
    """学生创建队伍：拉队友（至少 1 名）和指导老师（至少 1 名），可关联申报的比赛项目"""
    return await service.create_team(db, user, req)


@router.get("/mine", response_model=list[MyTeamItem])
async def list_my_teams(db: DB, user: CurrentUser):
    """当前登录用户所属的全部队伍（队长/队员/指导老师身份都会返回）"""
    return await service.list_my_teams(db, user)


@router.get("/application", response_model=ApplicationView)
async def get_application(db: DB, user: CurrentUser, comp_id: int):
    """比赛申报页聚合视图：比赛信息 + 我在该比赛的队伍 + 当前申报书"""
    return await service.get_application(db, user, comp_id)


@router.post("/{team_id}/application/document", response_model=ApplicationView)
async def upload_shenbao(
    team_id: int,
    db: DB,
    user: CurrentUser,
    file: UploadFile,
):
    """队长上传申报书（队伍状态 draft → submitted；比赛须处于报名中）"""
    return await service.upload_shenbao(db, user, team_id, file)


@router.get("/{team_id}/application/document")
async def download_shenbao(team_id: int, db: DB, user: CurrentUser):
    """下载当前申报书（队长/队友/指导老师都可下载）"""
    return await service.download_shenbao(db, user, team_id)


@router.delete("/{team_id}/application/document", response_model=ApplicationView)
async def delete_shenbao(team_id: int, db: DB, user: CurrentUser):
    """队长删除申报书（队伍状态 submitted → draft）"""
    return await service.delete_shenbao(db, user, team_id)


@router.post("/{team_id}/application/evidence", response_model=ApplicationView)
async def upload_zuozheng(
    team_id: int,
    db: DB,
    user: CurrentUser,
    files: list[UploadFile],
):
    """队长上传佐证材料（可多个文件，挂到当前最新版本下）"""
    return await service.upload_zuozheng(db, user, team_id, files)


@router.get("/{team_id}/application/evidence/{attachment_id}")
async def download_zuozheng(team_id: int, attachment_id: int, db: DB, user: CurrentUser):
    """下载一份佐证材料（队长/队友/指导老师都可下载）"""
    return await service.download_attachment_by_id(db, user, team_id, attachment_id)


@router.delete("/{team_id}/application/evidence/{attachment_id}", response_model=ApplicationView)
async def delete_zuozheng(team_id: int, attachment_id: int, db: DB, user: CurrentUser):
    """队长删除一份佐证材料"""
    return await service.delete_zuozheng(db, user, team_id, attachment_id)
