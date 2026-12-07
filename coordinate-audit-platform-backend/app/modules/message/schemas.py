from datetime import datetime

from pydantic import BaseModel, Field


class MessageItem(BaseModel):
    """一条站内消息：team_invite 邀请入队（要处理）/ team_left 有人退出 / team_kicked 你被移出"""

    id: int
    msg_type: str
    status: str
    is_read: int
    create_time: datetime
    handle_time: datetime | None = None
    # 邀请入队：邀请人、队伍、以什么身份加入
    sender_user_id: int | None = None
    sender_name: str | None = None
    team_id: int | None = None
    team_name: str | None = None
    comp_id: int | None = None
    comp_name: str | None = None
    invite_role: str | None = None
    reject_reason: str | None = None
    # 纯通知（退出 / 被移出队伍）的正文；邀请类消息为空
    content: str | None = None


class MessageListResponse(BaseModel):
    """我的消息列表：全部消息 + 未读数 + 待处理的邀请数"""

    # total 是消息总条数；items 只是当前这一页的
    items: list[MessageItem]
    total: int
    unread_count: int
    pending_count: int


class UnreadCountResponse(BaseModel):
    """未读消息数（布局里的红点角标用）"""

    unread_count: int


class InviteRejectRequest(BaseModel):
    """拒绝邀请的请求体：理由选填"""

    reject_reason: str | None = Field(default=None, max_length=200, description="拒绝理由，选填")


class TeamInviteRequest(BaseModel):
    """队长邀请成员的请求体：至少带一个人"""

    member_ids: list[int] = Field(default_factory=list, max_length=50, description="要邀请的队友用户 id")
    teacher_ids: list[int] = Field(default_factory=list, max_length=10, description="要邀请的指导老师用户 id")


class TeamInviteItem(BaseModel):
    """队伍详情页里的一条邀请记录"""

    message_id: int
    user_id: int
    real_name: str
    invite_role: str
    status: str
    reject_reason: str | None = None
    create_time: datetime
