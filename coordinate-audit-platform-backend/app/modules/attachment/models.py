from sqlalchemy import BigInteger, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


# 该表在 SQL 中没有 update_time 字段，因此不混入 UpdateAtMixin
class Attachment(Base, CreateAtMixin):
    __tablename__ = "attachment"
    __table_args__ = {"comment": "附件文件表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    version_id: Mapped[int] = mapped_column(BigInteger, comment="关联版本id")
    file_name: Mapped[str] = mapped_column(String(200), comment="原始文件名")
    file_path: Mapped[str] = mapped_column(String(300), comment="服务器存储路径")
    file_type: Mapped[str | None] = mapped_column(
        String(30), comment="文件类型 pdf/image/docx"
    )
    file_size: Mapped[int | None] = mapped_column(BigInteger, comment="文件大小(字节)")
    tag: Mapped[str | None] = mapped_column(String(30), comment="标签：申报书/佐证材料")
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
