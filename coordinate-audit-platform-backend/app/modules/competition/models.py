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
        comment="管理员开关：draft 草稿 / open 已发布（进入时间流转）/ closed 手动关闭",
    )
    create_user_id: Mapped[int] = mapped_column(BigInteger, comment="创建管理员id")
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )

    @property
    def phase(self) -> str:
        """当前阶段：不存数据库，用当前时间现场算（管理员开关优先于时间流转）。

        各时间字段为空时视为该边界不存在（如不填申报截止时间则一直处于报名中，
        直到管理员手动关闭）。
        """
        now = datetime.now()

        if self.status == "draft":
            return "未发布"
        if self.status == "closed":
            return "已关闭"

        if self.start_time is not None and now < self.start_time:
            return "未开始"

        if self.end_time is not None and now > self.end_time:
            # 申报已截止，接着看评审时间段
            if self.review_start is not None and now < self.review_start:
                return "待评审"
            if self.review_end is not None and now > self.review_end:
                return "已结束"
            return "评审中"
        return "报名中"
