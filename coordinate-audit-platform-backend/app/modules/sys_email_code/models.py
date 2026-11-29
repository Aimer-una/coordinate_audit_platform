from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class SysEmailCode(Base, CreateAtMixin, UpdateAtMixin):
    """邮箱验证码表（忘记密码）：一人一行，重发即覆盖"""

    __tablename__ = "sys_email_code"
    __table_args__ = {"comment": "邮箱验证码表（忘记密码）"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    username: Mapped[str] = mapped_column(String(50), unique=True, comment="学号/工号，一人一行，重发即覆盖")
    code_hash: Mapped[str] = mapped_column(String(255), comment="验证码哈希（pwdlib 处理，不存明文）")
    expire_time: Mapped[datetime] = mapped_column(DateTime, comment="过期时间（3 分钟）")
    attempts: Mapped[int] = mapped_column(
        Integer, server_default=text("0"), comment="错误尝试次数，达到上限作废"
    )
    last_sent_time: Mapped[datetime] = mapped_column(
        DateTime, comment="最近一次发送时间（60 秒限频用）"
    )
