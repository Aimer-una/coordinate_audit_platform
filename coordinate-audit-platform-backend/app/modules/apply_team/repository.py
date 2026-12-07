from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.team_member.models import TeamMember


async def get_by_id(db: AsyncSession, team_id: int) -> ApplyTeam | None:
    return await db.get(ApplyTeam, team_id)


async def get_my_team_for_comp(
    db: AsyncSession, user_id: int, comp_id: int
) -> tuple[ApplyTeam, str] | None:
    """查询用户在某比赛下的队伍和身份（一个比赛最多一支队伍），没有则 None"""
    result = await db.execute(
        select(ApplyTeam, TeamMember.member_role)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            ApplyTeam.comp_id == comp_id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
    )
    row = result.first()
    return (row[0], row[1]) if row else None


async def get_student_user_ids_by_comp(db: AsyncSession, comp_id: int) -> set[int]:
    """某比赛下所有队伍的学生成员（队长+队员）用户 id 集合。

    用于“同一比赛每人只能报一支队伍”的约束校验；指导老师不算（一个老师可以
    带同一比赛的多支队伍）。
    """
    result = await db.execute(
        select(TeamMember.user_id)
        .join(ApplyTeam, ApplyTeam.id == TeamMember.team_id)
        .where(
            ApplyTeam.comp_id == comp_id,
            ApplyTeam.is_deleted == 0,
            TeamMember.is_deleted == 0,
            TeamMember.member_role.in_(["leader", "member"]),
        )
    )
    return {uid for (uid,) in result.all()}


async def list_by_user(
    db: AsyncSession, user_id: int, offset: int | None = None, limit: int | None = None
) -> list[tuple[ApplyTeam, str]]:
    """用户所属的全部队伍（含队长/队员/指导老师身份）；传 offset 时只取其中一段。

    排序：需要我处理的（草稿 / 被老师退回）在前，其余按最后更新时间新的在前。
    """
    stmt = (
        select(ApplyTeam, TeamMember.member_role)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
        # 需要处理的排前面：apply_status 在这两个状态里时表达式为真（MySQL 里真 = 0 < 1）
        .order_by(
            ApplyTeam.apply_status.not_in(["draft", "teacher_reject"]).asc(),
            ApplyTeam.update_time.desc(),
            ApplyTeam.id.desc(),
        )
    )
    if offset is not None:
        stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return [(team, role) for team, role in result.all()]


async def count_by_user(db: AsyncSession, user_id: int) -> int:
    """用户所属的队伍总数（分页用），条件和 list_by_user 一致"""
    result = await db.execute(
        select(func.count())
        .select_from(ApplyTeam)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
    )
    return result.scalar_one()


async def list_members_by_team(db: AsyncSession, team_id: int) -> list[TeamMember]:
    """队伍的全部成员记录（含队长/队友/指导老师）"""
    result = await db.execute(
        select(TeamMember)
        .where(TeamMember.team_id == team_id, TeamMember.is_deleted == 0)
        .order_by(TeamMember.id.asc())
    )
    return list(result.scalars().all())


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
