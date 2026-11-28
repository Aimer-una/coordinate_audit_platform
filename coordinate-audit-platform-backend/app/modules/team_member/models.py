from sqlalchemy import BigInteger, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


# 该表在 SQL 中没有 update_time 字段，因此不混入 UpdateAtMixin
class TeamMember(Base, CreateAtMixin):
    __tablename__ = "team_member"
    __table_args__ = {"comment": "团队成员表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    team_id: Mapped[int] = mapped_column(BigInteger, comment="申报团队id")
    user_id: Mapped[int] = mapped_column(BigInteger, comment="学生用户id")
    member_role: Mapped[str] = mapped_column(String(20), comment="身份 leader队长 / member队员")
    student_id: Mapped[str | None] = mapped_column(String(30), comment="学号")
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
