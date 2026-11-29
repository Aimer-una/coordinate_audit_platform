from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.team_member.models import TeamMember


async def add_team_with_members(
    db: AsyncSession, team: ApplyTeam, member_specs: list[tuple[int, str]]
) -> ApplyTeam:
    """原子写入：队伍 + 全部成员记录（队长/队友/指导老师）一个事务提交。

    member_specs: [(user_id, member_role)]，先 flush 拿到队伍自增 id 再写成员外键。
    """
    db.add(team)
    await db.flush()
    for user_id, member_role in member_specs:
        db.add(TeamMember(team_id=team.id, user_id=user_id, member_role=member_role))
    await db.commit()
    await db.refresh(team)
    return team
