from sqlalchemy import BigInteger, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


# 该表在 SQL 中没有 update_time 字段，因此不混入 UpdateAtMixin
class ApplyFileVersion(Base, CreateAtMixin):
    __tablename__ = "apply_file_version"
    __table_args__ = {"comment": "申报材料版本表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    team_id: Mapped[int] = mapped_column(BigInteger, comment="申报团队id")
    version_no: Mapped[str] = mapped_column(String(20), comment="版本号 v1/v2")
    upload_user_id: Mapped[int] = mapped_column(BigInteger, comment="上传人id")
    remark: Mapped[str | None] = mapped_column(String(200), comment="版本修改备注")
    is_latest: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("1"), comment="是否最新版本 1是 0否"
    )
    status: Mapped[str | None] = mapped_column(
        String(20),
        server_default=text("'archived'"),
        comment="版本状态：active 当前编辑中 / archived 已封存（文件保留可追溯）",
    )
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
