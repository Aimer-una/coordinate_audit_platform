from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, Integer, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ReviewCriterion(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "review_criterion"
    __table_args__ = {"comment": "评审打分指标表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    comp_id: Mapped[int] = mapped_column(BigInteger, comment="关联竞赛id")
    criterion_name: Mapped[str] = mapped_column(String(50), comment="打分指标名称")
    criterion_desc: Mapped[str | None] = mapped_column(String(200), comment="指标说明")
    score_max: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), comment="该项满分")
    sort: Mapped[int | None] = mapped_column(
        Integer, server_default=text("0"), comment="排序号"
    )
    is_deleted: Mapped[int | None] = mapped_column(
        SmallInteger, server_default=text("0"), comment="逻辑删除"
    )
