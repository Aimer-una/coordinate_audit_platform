from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.message.models import SysMessage


def new_notification(
    receiver_user_id: int,
    sender_user_id: int | None,
    msg_type: str,
    team_id: int | None,
    invite_role: str | None,
    content: str,
) -> SysMessage:
    """构造一条纯通知（某人退出队伍 / 你被移出队伍）。只构造不落库，由调用方和业务修改放在同一个事务里提交。

    和邀请不同：没有待确认状态，收消息的人不需要做任何操作，content 直接存完整的一句话。
    """
    return SysMessage(
        receiver_user_id=receiver_user_id,
        sender_user_id=sender_user_id,
        msg_type=msg_type,
        team_id=team_id,
        invite_role=invite_role,
        content=content,
        status="notified",
        create_time=datetime.now(),
    )


async def mark_member_gone(db: AsyncSession, team_id: int, user_id: int, status: str) -> None:
    """成员退出 / 被移出队伍后，把他那条「已同意」的邀请记录改成 已退出(left) / 已移出(kicked)。

    这样队长在队伍详情页看到的是每个人当前的状态，而不是已经离开的人还显示「已同意」。
    不提交，由调用方和业务修改放在同一个事务里。
    """
    for message in await list_by_team(db, team_id):
        if message.receiver_user_id == user_id and message.status == "accepted":
            message.status = status
            message.handle_time = datetime.now()


async def get_by_id(db: AsyncSession, message_id: int) -> SysMessage | None:
    return await db.get(SysMessage, message_id)


async def list_by_receiver(
    db: AsyncSession, user_id: int, offset: int | None = None, limit: int | None = None
) -> list[SysMessage]:
    """某用户收到的消息：待处理的排最前，其余新的在前。传 offset 时只取其中一段"""
    stmt = select(SysMessage).where(SysMessage.receiver_user_id == user_id).order_by(
        # pending 排最前：MySQL 里「表达式为真」是 1，所以用降序
        (SysMessage.status == "pending").desc(), SysMessage.id.desc()
    )
    if offset is not None:
        stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def count_by_receiver(db: AsyncSession, user_id: int, **conditions) -> int:
    """某用户收到的消息条数，conditions 是 SysMessage 列上的等值条件（如 is_read=0）"""
    stmt = select(func.count()).select_from(SysMessage).where(SysMessage.receiver_user_id == user_id)
    for column, value in conditions.items():
        stmt = stmt.where(getattr(SysMessage, column) == value)
    result = await db.execute(stmt)
    return result.scalar_one()


async def list_by_team(db: AsyncSession, team_id: int) -> list[SysMessage]:
    """某支队伍发出的全部邀请（各种状态），按邀请先后排列"""
    result = await db.execute(
        select(SysMessage)
        .where(SysMessage.team_id == team_id, SysMessage.msg_type == "team_invite")
        .order_by(SysMessage.id.asc())
    )
    return list(result.scalars().all())


async def list_events_by_team(db: AsyncSession, team_id: int) -> list[SysMessage]:
    """某支队伍发生过的「退出 / 被移出 / 队长转让」通知，新的在前（队伍详情页的「队伍动态」用）"""
    result = await db.execute(
        select(SysMessage)
        .where(
            SysMessage.team_id == team_id,
            SysMessage.msg_type.in_(["team_left", "team_kicked"]),
        )
        .order_by(SysMessage.id.desc())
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
