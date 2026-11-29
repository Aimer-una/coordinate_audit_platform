from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, Integer, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ApplyTeam(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "apply_team"
    __table_args__ = {"comment": "申报团队项目表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    comp_id: Mapped[int | None] = mapped_column(
        BigInteger, comment="所属竞赛id，可空（未关联比赛时为空）"
    )
    team_name: Mapped[str] = mapped_column(String(100), comment="项目/团队名称")
    project_intro: Mapped[str | None] = mapped_column(Text, comment="项目简介摘要")
    leader_user_id: Mapped[int] = mapped_column(BigInteger, comment="队长学生id")
    teacher_user_id: Mapped[int | None] = mapped_column(
        BigInteger, comment="指导老师id，可为空"
    )
    apply_status: Mapped[str | None] = mapped_column(
        String(20),
        server_default=text("'draft'"),
        comment="状态：draft/submitted/teacher_pass/teacher_reject/review_finish",
    )
    final_score: Mapped[Decimal | None] = mapped_column(
        DECIMAL(6, 2), comment="最终加权总分"
    )
    rank_num: Mapped[int | None] = mapped_column(Integer, comment="名次")
    reject_reason: Mapped[str | None] = mapped_column(Text, comment="导师驳回理由")
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
