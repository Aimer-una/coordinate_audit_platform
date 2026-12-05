from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_file_version.models import ApplyFileVersion
from app.modules.attachment.models import Attachment

# 版本状态：active = 当前正在编辑/审核的版本；archived = 已封存，文件保留供老师追溯
STATUS_ACTIVE = "active"
STATUS_ARCHIVED = "archived"


async def get_by_id(db: AsyncSession, attachment_id: int) -> Attachment | None:
    return await db.get(Attachment, attachment_id)


async def add(db: AsyncSession, attachment: Attachment) -> Attachment:
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return attachment


async def list_by_version(db: AsyncSession, version_id: int) -> list[Attachment]:
    """版本下的附件（含已移除的——移除只是挪走，不删除记录）"""
    result = await db.execute(
        select(Attachment)
        .where(Attachment.version_id == version_id)
        .order_by(Attachment.id.asc())
    )
    return list(result.scalars().all())


async def get_current_shenbao(db: AsyncSession, team_id: int) -> Attachment | None:
    """队伍当前的申报书：active 版本下 tag=申报书 的附件"""
    result = await db.execute(
        select(Attachment)
        .join(ApplyFileVersion, ApplyFileVersion.id == Attachment.version_id)
        .where(
            ApplyFileVersion.team_id == team_id,
            ApplyFileVersion.status == STATUS_ACTIVE,
            Attachment.tag == "申报书",
        )
        .order_by(Attachment.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_current_zuozheng(db: AsyncSession, team_id: int) -> list[Attachment]:
    """队伍 active 版本下的佐证材料（tag=佐证材料），按上传先后"""
    result = await db.execute(
        select(Attachment)
        .join(ApplyFileVersion, ApplyFileVersion.id == Attachment.version_id)
        .where(
            ApplyFileVersion.team_id == team_id,
            ApplyFileVersion.status == STATUS_ACTIVE,
            Attachment.tag == "佐证材料",
        )
        .order_by(Attachment.id.asc())
    )
    return list(result.scalars().all())


async def get_latest_version(db: AsyncSession, team_id: int) -> ApplyFileVersion | None:
    """队伍当前 active 版本（status=active）；没有在编辑中的版本则返回 None"""
    result = await db.execute(
        select(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team_id, ApplyFileVersion.status == STATUS_ACTIVE)
        .order_by(ApplyFileVersion.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def soft_delete(db: AsyncSession, attachment: Attachment) -> None:
    """软删除：数据库标记已删，MinIO 里的对象保留（可恢复）。

    注意：申报材料的“删除”一律不走这里——学生删除只是从当前提交里移除，
    记录必须保留给老师追溯。详见 apply_team/service.py 的 _remove_from_current。
    """
    attachment.is_deleted = 1
    await db.commit()
