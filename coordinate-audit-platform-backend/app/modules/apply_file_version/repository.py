from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_file_version.models import ApplyFileVersion


async def get_by_id(db: AsyncSession, version_id: int) -> ApplyFileVersion | None:
    return await db.get(ApplyFileVersion, version_id)


async def count_by_team(db: AsyncSession, team_id: int) -> int:
    """统计队伍已有版本数（含已删除的行，保证版本号不回退复用）"""
    result = await db.execute(
        select(func.count()).select_from(ApplyFileVersion).where(ApplyFileVersion.team_id == team_id)
    )
    return result.scalar_one()


async def create_version(
    db: AsyncSession, team_id: int, upload_user_id: int, version_no: str, remark: str | None
) -> ApplyFileVersion:
    """创建新版本并把该队伍的旧版本全部置为非最新（一个事务提交）"""
    await db.execute(
        update(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team_id)
        .values(is_latest=0, status="archived")
    )
    version = ApplyFileVersion(
        team_id=team_id,
        version_no=version_no,
        upload_user_id=upload_user_id,
        remark=remark,
        is_latest=1,
        # 新建的版本是“当前版本”，旧版本在上面已全部封存
        status="active",
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    return version


async def list_by_team(db: AsyncSession, team_id: int) -> list[ApplyFileVersion]:
    """队伍的版本列表（含已删除的行，保证版本号连续），新版本在前"""
    result = await db.execute(
        select(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team_id)
        .order_by(ApplyFileVersion.id.desc())
    )
    return list(result.scalars().all())
