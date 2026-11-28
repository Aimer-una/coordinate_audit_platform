from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.competition.models import Competition


async def get_by_id(db: AsyncSession, comp_id: int) -> Competition | None:
    return await db.get(Competition, comp_id)


async def add(db: AsyncSession, competition: Competition) -> Competition:
    db.add(competition)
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


async def list_open(db: AsyncSession, now: datetime) -> list[Competition]:
    """学生视角：申报期内的比赛（状态 open，且当前时间在申报起止范围内，时间为空视为不限制）。

    排序按申报截止时间升序、无截止时间的排后面（用 IS NULL 布尔排序模拟，
    MySQL 不支持 NULLS LAST 语法）。
    """
    result = await db.execute(
        select(Competition)
        .where(
            Competition.is_deleted == 0,
            Competition.status == "open",
            (Competition.start_time.is_(None)) | (Competition.start_time <= now),
            (Competition.end_time.is_(None)) | (Competition.end_time >= now),
        )
        .order_by(Competition.end_time.is_(None).asc(), Competition.end_time.asc())
    )
    return list(result.scalars().all())
