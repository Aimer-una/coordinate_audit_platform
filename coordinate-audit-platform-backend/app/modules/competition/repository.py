from datetime import datetime

from sqlalchemy import and_, case, exists, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.competition.models import Competition
from app.modules.team_member.models import TeamMember


async def get_by_id(db: AsyncSession, comp_id: int) -> Competition | None:
    return await db.get(Competition, comp_id)


async def add(db: AsyncSession, competition: Competition) -> Competition:
    db.add(competition)
    await db.commit()
    await db.refresh(competition)
    return competition


async def update(db: AsyncSession, competition: Competition, changes: dict) -> Competition:
    """按字典修改比赛字段并提交"""
    for field, value in changes.items():
        setattr(competition, field, value)
    await db.commit()
    await db.refresh(competition)
    return competition


async def list_all(db: AsyncSession) -> list[Competition]:
    """管理员视角：全部未删除的比赛项目"""
    result = await db.execute(
        select(Competition)
        .where(Competition.is_deleted == 0)
        .order_by(Competition.id.desc())
    )
    return list(result.scalars().all())


async def list_for_students(
    db: AsyncSession,
    now: datetime,
    user_id: int,
    offset: int | None = None,
    limit: int | None = None,
) -> list[Competition]:
    """学生视角：除“已结束/草稿/手动关闭”外的比赛都可见（未开始/报名中/待评审/评审中）。

    “已结束”用评审截止时间判定：review_end 过了就是结束（没填评审时间则不受此限）；
    草稿和手动关闭由 status 排除。排序分三段（见 _sort_key）：
    我参加且还没结束的 → 我没参加还能报名的（报名截止近的在前）→ 其余（新的在前）。
    """
    stmt = (
        select(Competition)
        .where(*_student_conditions(now))
        .order_by(*_sort_key(now, user_id))
    )
    if offset is not None:
        stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _student_conditions(now: datetime) -> tuple:
    """学生可见的比赛条件：草稿未发布、手动关闭的不出现；创建接口只允许 draft/open，这里显式排除更稳"""
    return (
        Competition.is_deleted == 0,
        Competition.status.not_in(["draft", "closed"]),
        (Competition.review_end.is_(None)) | (Competition.review_end >= now),
    )


def _sort_key(now: datetime, user_id: int) -> tuple:
    """学生视角的排序规则，分页必须在这里排好（每一段最后都带 id，保证翻页时顺序稳定）。

    第 1 段：我参加了的（比赛还在进行，看审核进度最有用）
    第 2 段：我没参加、现在还能报名的，报名截止时间近的排前面；没填截止时间的排最后
    第 3 段：其余（我没参加的 评审中 / 已结束），新的在前
    """
    # 我在这场比赛里有没有队伍（队长 / 队员 / 指导老师都算）
    joined = exists(
        select(1)
        .select_from(TeamMember)
        .join(ApplyTeam, ApplyTeam.id == TeamMember.team_id)
        .where(
            ApplyTeam.comp_id == Competition.id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
    )
    # 现在还能不能报名：没填截止时间就一直在报名中（学生列表里本来就没有已结束的比赛）
    joinable = or_(Competition.end_time.is_(None), Competition.end_time >= now)
    # MySQL 里「表达式为真」是 1；所以写成 (不满足的条件) 让假的排后面
    segment = case(
        (joined, 1),
        (and_(not_(joined), joinable), 2),
        else_=3,
    )
    return (
        segment,
        # 没填截止时间的排后面
        Competition.end_time.is_(None).asc(),
        # 只有第 2 段看截止时间（近的在前）；其它两段这里都是 NULL，互相相等
        case((segment == 2, Competition.end_time)).asc(),
        Competition.start_time.desc(),
        Competition.id.desc(),
    )


async def count_for_students(db: AsyncSession, now: datetime) -> int:
    """学生可见的比赛总数（分页用）"""
    result = await db.execute(select(func.count()).select_from(Competition).where(*_student_conditions(now)))
    return result.scalar_one()


async def list_finished(
    db: AsyncSession, now: datetime, offset: int | None = None, limit: int | None = None
) -> list[Competition]:
    """评审已结束的比赛：过了评审截止时间，或被管理员手动关闭。排行榜入口用。

    没填评审截止时间又没手动关闭的比赛不算结束（评审还没完，排名不能公开）。
    """
    stmt = select(Competition).where(*_finished_conditions(now)).order_by(Competition.review_end.desc())
    if offset is not None:
        stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _finished_conditions(now: datetime) -> tuple:
    """评审已结束的比赛条件：已发布，并且已被管理员关闭或评审截止时间已过"""
    return (
        Competition.is_deleted == 0,
        Competition.status.not_in(["draft"]),
        (Competition.status == "closed") | (Competition.review_end < now),
    )


async def count_finished(db: AsyncSession, now: datetime) -> int:
    """评审已结束的比赛总数（分页用）"""
    result = await db.execute(select(func.count()).select_from(Competition).where(*_finished_conditions(now)))
    return result.scalar_one()
