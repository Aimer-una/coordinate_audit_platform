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
