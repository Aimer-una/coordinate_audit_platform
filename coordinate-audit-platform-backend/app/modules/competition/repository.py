from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.competition.models import Competition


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


# 学生列表里会出现的四个阶段，以及它们在 SQL 里的编号（见 _phase_rank）
STUDENT_PHASE_RANKS = {"报名中": 1, "评审中": 2, "待评审": 3, "未开始": 4}


async def list_for_students(
    db: AsyncSession,
    now: datetime,
    user_id: int,
    offset: int | None = None,
    limit: int | None = None,
    phase: str | None = None,
) -> list[Competition]:
    """学生视角：除“已结束/草稿/手动关闭”外的比赛都可见（未开始/报名中/待评审/评审中）。

    “已结束”用评审截止时间判定：review_end 过了就是结束（没填评审时间则不受此限）；
    草稿和手动关闭由 status 排除。排序先按阶段：报名中 → 评审中 → 待评审 → 未开始（见 _sort_key）。
    传 phase 就只返回这个阶段的比赛（「全部」时不传）。
    """
    stmt = select(Competition).where(*_student_conditions(now))
    if phase is not None:
        stmt = stmt.where(_phase_rank(now) == STUDENT_PHASE_RANKS[phase])
    stmt = stmt.order_by(*_sort_key(now))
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


def _sort_key(now: datetime) -> tuple:
    """学生视角的排序规则。列表是后端分页的，必须在这里排好（最后带 id，保证翻页时顺序稳定）。

    先按阶段：报名中 → 评审中 → 待评审 → 未开始（学生列表里只会出现这四个阶段）；
    同一阶段内：报名中的申报截止时间近的在前（没填截止时间的在后），其余按申报开始时间新的在前。
    阶段的判断和 Competition.phase 用同一套时间规则，保证顺序和卡片上显示的阶段一致。
    """
    rank = _phase_rank(now)
    return (
        rank,
        # 没填申报截止时间的排后面
        Competition.end_time.is_(None).asc(),
        # 只有「报名中」按截止时间排（近的在前）；其它阶段不看这个时间
        case((rank == 1, Competition.end_time)).asc(),
        Competition.start_time.desc(),
        Competition.id.desc(),
    )


async def count_for_students(db: AsyncSession, now: datetime, phase: str | None = None) -> int:
    """学生可见的比赛总数（分页用）；传 phase 就只数这个阶段"""
    stmt = select(func.count()).select_from(Competition).where(*_student_conditions(now))
    if phase is not None:
        stmt = stmt.where(_phase_rank(now) == STUDENT_PHASE_RANKS[phase])
    result = await db.execute(stmt)
    return result.scalar_one()


async def count_students_by_phase(db: AsyncSession, now: datetime) -> dict[str, int]:
    """学生可见的比赛里，每个阶段各有多少场（列表页顶部的阶段筛选用）。没看到的阶段也带上，值是 0"""
    rank = _phase_rank(now).label("rank")
    stmt = select(rank, func.count()).where(*_student_conditions(now)).group_by(rank)
    result = await db.execute(stmt)
    found = {number: count for number, count in result.all()}
    return {phase: found.get(number, 0) for phase, number in STUDENT_PHASE_RANKS.items()}


def _phase_rank(now: datetime):
    """比赛的阶段编号：1 报名中 / 2 评审中 / 3 待评审 / 4 未开始。

    判断规则和 Competition.phase 用的是同一套时间，所以排序、筛选和卡片上显示的阶段是一致的。
    """
    end_time, review_start = Competition.end_time, Competition.review_start
    started = Competition.start_time.is_(None) | (Competition.start_time <= now)
    # 报名中：已经开始申报，且还没到申报截止时间
    signing_up = started & (end_time.is_(None) | (end_time >= now))
    # 评审中：申报已截止，评审已经开始
    reviewing = (end_time < now) & review_start.is_not(None) & (review_start <= now)
    # 待评审：申报已截止，还没到评审开始时间
    pending_review = end_time.is_not(None) & (end_time < now) & (review_start.is_(None) | (review_start > now))
    return case(
        (signing_up, 1),
        (reviewing, 2),
        (pending_review, 3),
        else_=4,  # 未开始
    )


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
