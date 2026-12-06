from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.message.models import SysMessage


async def get_by_id(db: AsyncSession, message_id: int) -> SysMessage | None:
    return await db.get(SysMessage, message_id)


async def list_by_receiver(db: AsyncSession, user_id: int) -> list[SysMessage]:
    """某用户收到的全部消息，新的在前"""
    result = await db.execute(
        select(SysMessage).where(SysMessage.receiver_user_id == user_id).order_by(SysMessage.id.desc())
    )
    return list(result.scalars().all())


async def list_by_team(db: AsyncSession, team_id: int) -> list[SysMessage]:
    """某支队伍发出的全部邀请（各种状态），按邀请先后排列"""
    result = await db.execute(
        select(SysMessage)
        .where(SysMessage.team_id == team_id, SysMessage.msg_type == "team_invite")
        .order_by(SysMessage.id.asc())
    )
    return list(result.scalars().all())


async def add_all(db: AsyncSession, messages: list[SysMessage]) -> None:
    """一次写入多条消息并提交"""
    db.add_all(messages)
    await db.commit()


async def mark_all_read(db: AsyncSession, user_id: int) -> None:
    """把某用户的未读消息全部标记为已读"""
    await db.execute(
        update(SysMessage).where(SysMessage.receiver_user_id == user_id, SysMessage.is_read == 0).values(is_read=1)
    )
    await db.commit()
