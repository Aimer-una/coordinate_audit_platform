from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sys_user.models import SysUser


async def get_by_username(db: AsyncSession, username: str) -> SysUser | None:
    """按登录账号查用户（排除已逻辑删除的）"""
    result = await db.execute(
        select(SysUser).where(SysUser.username == username, SysUser.is_deleted == 0)
    )
    return result.scalar_one_or_none()


async def count_by_role(db: AsyncSession, role: str) -> int:
    """统计某角色的用户数量（用于启动时判断是否需要引导管理员）"""
    result = await db.execute(
        select(func.count())
        .select_from(SysUser)
        .where(SysUser.role == role, SysUser.is_deleted == 0)
    )
    return result.scalar_one()


async def add(db: AsyncSession, user: SysUser) -> SysUser:
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def get_by_ids(db: AsyncSession, user_ids: list[int]) -> list[SysUser]:
    """按 id 批量查有效用户（未删除）"""
    if not user_ids:
        return []
    result = await db.execute(
        select(SysUser).where(SysUser.id.in_(user_ids), SysUser.is_deleted == 0)
    )
    return list(result.scalars().all())


async def search_by_role(
    db: AsyncSession, role: str, keyword: str, exclude_user_id: int, limit: int = 20
) -> list[SysUser]:
    """按角色 + 关键字（学号/工号或姓名模糊）搜索正常状态的用户，排除当前用户"""
    like = f"%{keyword}%"
    result = await db.execute(
        select(SysUser)
        .where(
            SysUser.role == role,
            SysUser.is_deleted == 0,
            SysUser.status == 1,
            SysUser.id != exclude_user_id,
            (SysUser.username.like(like)) | (SysUser.real_name.like(like)),
        )
        .order_by(SysUser.id.asc())
        .limit(limit)
    )
    return list(result.scalars().all())
