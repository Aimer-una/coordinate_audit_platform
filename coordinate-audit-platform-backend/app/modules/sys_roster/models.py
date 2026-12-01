from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class SysRoster(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "sys_roster"
    __table_args__ = (
        Index("uk_user_no", "user_no", unique=True),
        Index("idx_user_type", "user_type"),
        Index("idx_academy", "academy"),
        Index("idx_activate_expire_time", "activate_expire_time"),
        {"comment": "校内人员名单表（学生/教师账号）"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    user_no: Mapped[str] = mapped_column(String(50), comment="学号/工号")
    user_type: Mapped[str] = mapped_column(String(20), comment="用户类型：student/teacher")
    real_name: Mapped[str] = mapped_column(String(30), comment="真实姓名，注册时核对用")
    academy: Mapped[str | None] = mapped_column(String(50), comment="学院，注册时带到账号里")
    grade_year: Mapped[str | None] = mapped_column(String(10), comment="届，如 2026（教师为空）")
    class_name: Mapped[str | None] = mapped_column(String(50), comment="班级（教师为空）")
    activate_code: Mapped[str | None] = mapped_column(
        String(255), comment="激活码哈希（pwdlib 处理，不存明文）"
    )
    activate_expire_time: Mapped[datetime | None] = mapped_column(
        DateTime, comment="激活码过期时间，建议 24 小时"
    )
    is_activated: Mapped[int] = mapped_column(
        SmallInteger, server_default=text("0"), comment="是否已激活注册：0-否，1-是"
    )
    is_deleted: Mapped[int] = mapped_column(
        SmallInteger, server_default=text("0"), comment="是否删除：0-否，1-是"
    )
