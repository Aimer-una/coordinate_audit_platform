from sqlalchemy import BigInteger, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class SysUser(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "sys_user"
    __table_args__ = {"comment": "系统用户表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    username: Mapped[str] = mapped_column(
        String(50), unique=True, comment="登录账号(学号/工号)"
    )
    password: Mapped[str] = mapped_column(String(100), comment="加密密码")
    real_name: Mapped[str] = mapped_column(String(30), comment="真实姓名")
    phone: Mapped[str | None] = mapped_column(String(20), comment="联系电话")
    email: Mapped[str | None] = mapped_column(String(50), comment="邮箱")
    role: Mapped[str] = mapped_column(String(20), comment="角色：student/teacher/judge/admin")
    academy: Mapped[str | None] = mapped_column(String(50), comment="学院")
    grade_year: Mapped[str | None] = mapped_column(String(10), comment="届，如 2026（冗余自名单，教师为空）")
    class_name: Mapped[str | None] = mapped_column(String(50), comment="班级（冗余自名单，教师为空）")
    status: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("1"), comment="状态 0禁用 1正常"
    )
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除 0未删 1已删"
    )
