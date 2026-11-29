from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.modules.competition import repository
from app.modules.competition.models import Competition
from app.modules.competition.schemas import (
    CompetitionCreateRequest,
    CompetitionItem,
    CompetitionListResponse,
)


async def create_competition(db: AsyncSession, req: CompetitionCreateRequest, admin_id: int) -> CompetitionItem:
    """管理员创建比赛项目"""
    competition = Competition(
        comp_name=req.comp_name,
        comp_type=req.comp_type,
        comp_desc=req.comp_desc,
        max_members=req.max_members,
        max_teachers=req.max_teachers,
        start_time=req.start_time,
        end_time=req.end_time,
        review_start=req.review_start,
        review_end=req.review_end,
        status=req.status,
        create_user_id=admin_id,
    )
    competition = await repository.add(db, competition)
    return CompetitionItem.model_validate(competition)


async def list_for_user(db: AsyncSession, role: str) -> CompetitionListResponse:
    """比赛列表：管理员看全部，学生等角色看除“已结束/草稿/手动关闭”外的比赛"""
    if role == "admin":
        competitions = await repository.list_all(db)
    else:
        competitions = await repository.list_for_students(db, datetime.now())
    return CompetitionListResponse(
        total=len(competitions),
        items=[CompetitionItem.model_validate(c) for c in competitions],
    )
