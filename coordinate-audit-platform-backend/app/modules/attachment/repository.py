from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_file_version.models import ApplyFileVersion
from app.modules.attachment.models import Attachment


async def get_by_id(db: AsyncSession, attachment_id: int) -> Attachment | None:
    return await db.get(Attachment, attachment_id)


async def add(db: AsyncSession, attachment: Attachment) -> Attachment:
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return attachment


async def list_by_version(db: AsyncSession, version_id: int) -> list[Attachment]:
    """版本下的有效附件（未删除的）"""
    result = await db.execute(
        select(Attachment)
        .where(Attachment.version_id == version_id, Attachment.is_deleted == 0)
        .order_by(Attachment.id.asc())
    )
    return list(result.scalars().all())


async def get_current_shenbao(db: AsyncSession, team_id: int) -> Attachment | None:
    """队伍当前的申报书：最新一次上传的、tag=申报书 且未删除的附件"""
    result = await db.execute(
        select(Attachment)
        .join(ApplyFileVersion, ApplyFileVersion.id == Attachment.version_id)
        .where(
            ApplyFileVersion.team_id == team_id,
            Attachment.tag == "申报书",
            Attachment.is_deleted == 0,
        )
        .order_by(Attachment.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_current_zuozheng(db: AsyncSession, team_id: int) -> list[Attachment]:
    """队伍当前版本下的佐证材料（tag=佐证材料 且未删除），按上传先后"""
    result = await db.execute(
        select(Attachment)
        .join(ApplyFileVersion, ApplyFileVersion.id == Attachment.version_id)
        .where(
            ApplyFileVersion.team_id == team_id,
            ApplyFileVersion.is_latest == 1,
            Attachment.tag == "佐证材料",
            Attachment.is_deleted == 0,
        )
        .order_by(Attachment.id.asc())
    )
    return list(result.scalars().all())


async def get_latest_version(db: AsyncSession, team_id: int) -> ApplyFileVersion | None:
    """队伍当前最新版本（is_latest=1）"""
    result = await db.execute(
        select(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team_id, ApplyFileVersion.is_latest == 1)
        .order_by(ApplyFileVersion.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def soft_delete(db: AsyncSession, attachment: Attachment) -> None:
    """软删除：数据库标记已删，MinIO 里的对象保留（可恢复）"""
    attachment.is_deleted = 1
    await db.commit()
