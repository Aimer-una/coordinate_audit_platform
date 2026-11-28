from sqlalchemy import BigInteger, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


# 该表在 SQL 中没有 update_time 字段，因此不混入 UpdateAtMixin
class JudgeAllocation(Base, CreateAtMixin):
    __tablename__ = "judge_allocation"
    __table_args__ = {"comment": "评委项目分配表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    team_id: Mapped[int] = mapped_column(BigInteger, comment="申报项目id")
    judge_user_id: Mapped[int] = mapped_column(BigInteger, comment="评委id")
    is_finish: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="是否完成打分 0未评 1已评"
    )
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
