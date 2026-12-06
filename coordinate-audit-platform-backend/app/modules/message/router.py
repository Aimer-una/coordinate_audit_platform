from fastapi import APIRouter

from app.core.deps import DB, CurrentUser
from app.modules.message import service
from app.modules.message.schemas import (
    InviteRejectRequest,
    MessageItem,
    MessageListResponse,
    UnreadCountResponse,
)

# 站内消息：目前只有队长邀请入队；表结构按通用消息设计
router = APIRouter(prefix="/api/messages", tags=["站内消息"])


@router.get("", response_model=MessageListResponse)
async def list_my_messages(db: DB, user: CurrentUser):
    """我的消息列表（新的在前），附带未读数和待处理的邀请数"""
    return await service.list_my_messages(db, user)


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(db: DB, user: CurrentUser):
    """未读消息数（布局上的红点角标用）"""
    return UnreadCountResponse(unread_count=await service.count_unread(db, user))


@router.post("/read", response_model=UnreadCountResponse)
async def mark_all_read(db: DB, user: CurrentUser):
    """把我的消息全部标记为已读"""
    await service.mark_all_read(db, user)
    return UnreadCountResponse(unread_count=0)


@router.post("/{message_id}/accept", response_model=MessageItem)
async def accept_invitation(message_id: int, db: DB, user: CurrentUser):
    """同意入队邀请：加入队伍"""
    return await service.accept_invitation(db, user, message_id)


@router.post("/{message_id}/reject", response_model=MessageItem)
async def reject_invitation(message_id: int, req: InviteRejectRequest, db: DB, user: CurrentUser):
    """拒绝入队邀请：理由选填"""
    return await service.reject_invitation(db, user, message_id, req.reject_reason)
