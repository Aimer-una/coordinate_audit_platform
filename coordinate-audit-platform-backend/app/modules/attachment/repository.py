from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


async def soft_delete(db: AsyncSession, attachment: Attachment) -> None:
    """软删除：数据库标记已删，MinIO 里的对象保留（可恢复）"""
    attachment.is_deleted = 1
    await db.commit()
