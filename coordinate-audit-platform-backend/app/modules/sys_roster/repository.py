from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sys_roster.models import SysRoster


async def get_by_user_no(db: AsyncSession, user_no: str) -> SysRoster | None:
    """按学号/工号查名单（添加时查重用）"""
    result = await db.execute(
        select(SysRoster).where(SysRoster.user_no == user_no, SysRoster.is_deleted == 0)
    )
    return result.scalar_one_or_none()


async def get_by_id(db: AsyncSession, member_id: int) -> SysRoster | None:
    return await db.get(SysRoster, member_id)


async def add(db: AsyncSession, member: SysRoster) -> SysRoster:
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member


async def page(
    db: AsyncSession,
    user_type: str | None,
    keyword: str | None,
    offset: int,
    limit: int,
) -> tuple[list[SysRoster], int]:
    """分页查询名单，支持按类型和关键字（学号/姓名模糊）筛选"""
    stmt = select(SysRoster).where(SysRoster.is_deleted == 0)
    count_stmt = select(func.count()).select_from(SysRoster).where(SysRoster.is_deleted == 0)
    if user_type:
        cond = SysRoster.user_type == user_type
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if keyword:
        cond = SysRoster.user_no.contains(keyword) | SysRoster.real_name.contains(keyword)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    total = (await db.execute(count_stmt)).scalar_one()
    items = (
        await db.execute(stmt.order_by(SysRoster.id.desc()).offset(offset).limit(limit))
    ).scalars().all()
    return list(items), total


async def set_activate_code(
    db: AsyncSession, member: SysRoster, code_hash: str, expire_time: datetime
) -> None:
    """写入激活码哈希和过期时间（重新生成即覆盖，旧码失效）"""
    member.activate_code = code_hash
    member.activate_expire_time = expire_time
    await db.commit()
    await db.refresh(member)


async def mark_activated(db: AsyncSession, member: SysRoster) -> None:
    """注册成功后标记为已激活并清空激活码：一个码只能用一次，管理员端也能看出状态"""
    member.is_activated = 1
    member.activate_code = None
    member.activate_expire_time = None
    await db.commit()


async def delete(db: AsyncSession, member: SysRoster) -> None:
    """从名单里删掉一个成员（直接删这一行）。

    只允许删还没激活的：学号上有唯一索引，如果只标记 is_deleted，
    以后再把同一个学号加进来会撞唯一索引。
    """
    await db.delete(member)
    await db.commit()
