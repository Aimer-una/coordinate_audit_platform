from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.team_member.models import TeamMember


async def soft_delete(db: AsyncSession, team_id: int, user_id: int) -> None:
    """把某人的成员记录标记为已删除（退出 / 被移出队伍）。不提交，由调用方的事务决定"""
    await db.execute(
        update(TeamMember)
        .where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
        )
        .values(is_deleted=1)
    )


async def update_role(db: AsyncSession, team_id: int, user_id: int, role: str) -> None:
    """修改某人在队伍里的身份（转让队长时用）。不提交，由调用方的事务决定"""
    await db.execute(
        update(TeamMember)
        .where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
        )
        .values(member_role=role)
    )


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
