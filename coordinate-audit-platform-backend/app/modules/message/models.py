from datetime import datetime

from sqlalchemy import BigInteger, DateTime, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


class SysMessage(Base, CreateAtMixin):
    """站内消息。目前只有一种：队长邀请入队（msg_type=team_invite）。

    表结构按通用消息设计，以后「队伍提交了申报待审核」「申报被驳回」这类通知
    也可以存进来（用 msg_type 区分，正文放 content）。
    """

    __tablename__ = "sys_message"
    __table_args__ = {"comment": "站内消息表（邀请入队等通知）"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    receiver_user_id: Mapped[int] = mapped_column(BigInteger, comment="接收人用户id")
    sender_user_id: Mapped[int | None] = mapped_column(
        BigInteger, comment="发送人用户id（邀请入队时是队长）"
    )
    msg_type: Mapped[str] = mapped_column(
        String(30), server_default=text("'team_invite'"), comment="消息类型：team_invite 邀请入队"
    )
    content: Mapped[str | None] = mapped_column(
        Text, comment="消息正文（邀请类消息不存文字，展示时按队伍信息现拼）"
    )
    team_id: Mapped[int | None] = mapped_column(BigInteger, comment="关联的队伍id")
    # 邀请入队的身份：member 队友 / teacher 指导老师
    invite_role: Mapped[str | None] = mapped_column(String(20), comment="邀请加入的身份 member/teacher")
    # pending 待确认 / accepted 已同意 / rejected 已拒绝 / cancelled 队长撤回 / expired 已失效
    status: Mapped[str] = mapped_column(
        String(20), server_default=text("'pending'"), comment="状态"
    )
    reject_reason: Mapped[str | None] = mapped_column(String(200), comment="拒绝理由（选填）")
    is_read: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("'0'"), comment="是否已读 0未读 1已读"
    )
    handle_time: Mapped[datetime | None] = mapped_column(DateTime, comment="同意/拒绝/撤回的时间")
