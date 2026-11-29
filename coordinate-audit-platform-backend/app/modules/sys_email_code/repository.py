from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sys_email_code.models import SysEmailCode


async def get_by_username(db: AsyncSession, username: str) -> SysEmailCode | None:
    result = await db.execute(
        select(SysEmailCode).where(SysEmailCode.username == username)
    )
    return result.scalar_one_or_none()


async def upsert(
    db: AsyncSession, username: str, code_hash: str, expire_time: datetime, now: datetime
) -> None:
    """写入（或覆盖）验证码记录：重发即覆盖旧码，尝试次数清零"""
    record = await get_by_username(db, username)
    if record is None:
        db.add(
            SysEmailCode(
                username=username,
                code_hash=code_hash,
                expire_time=expire_time,
                attempts=0,
                last_sent_time=now,
            )
        )
    else:
        record.code_hash = code_hash
        record.expire_time = expire_time
        record.attempts = 0
        record.last_sent_time = now
    await db.commit()


async def increase_attempts(db: AsyncSession, record: SysEmailCode) -> None:
    """验证码输错一次记一次，达到上限后作废"""
    record.attempts += 1
    await db.commit()


async def delete(db: AsyncSession, record: SysEmailCode) -> None:
    """重置成功后删除记录：一个验证码只能用一次"""
    await db.delete(record)
    await db.commit()
