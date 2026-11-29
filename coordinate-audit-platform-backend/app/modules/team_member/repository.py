from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.team_member.models import TeamMember


async def get_role(db: AsyncSession, team_id: int, user_id: int) -> str | None:
    """查询用户在某队伍中的角色（leader/member/teacher），不在队伍中返回 None"""
    result = await db.execute(
        select(TeamMember.member_role).where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
        )
    )
    return result.scalar_one_or_none()
