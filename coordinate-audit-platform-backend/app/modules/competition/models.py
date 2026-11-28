from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class Competition(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "competition"
    __table_args__ = {"comment": "竞赛信息表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    comp_name: Mapped[str] = mapped_column(String(100), comment="竞赛名称")
    comp_type: Mapped[str | None] = mapped_column(
        String(50), comment="竞赛类型：学科竞赛/大创项目/课程竞赛"
    )
    comp_desc: Mapped[str | None] = mapped_column(Text, comment="竞赛简介、申报要求")
    max_members: Mapped[int] = mapped_column(
        Integer, server_default=text("5"), comment="每队最多队友数（不含队长）"
    )
    max_teachers: Mapped[int] = mapped_column(
        Integer, server_default=text("1"), comment="每队最多指导老师数"
    )
    start_time: Mapped[datetime | None] = mapped_column(DateTime, comment="申报开始时间")
    end_time: Mapped[datetime | None] = mapped_column(DateTime, comment="申报截止时间")
    review_start: Mapped[datetime | None] = mapped_column(DateTime, comment="评审开始时间")
    review_end: Mapped[datetime | None] = mapped_column(DateTime, comment="评审截止时间")
    status: Mapped[str | None] = mapped_column(
        String(20),
        server_default=text("'draft'"),
        comment="状态：draft/open/reviewing/finished/closed",
    )
    create_user_id: Mapped[int] = mapped_column(BigInteger, comment="创建管理员id")
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
