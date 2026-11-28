from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ReviewScore(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "review_score"
    __table_args__ = {"comment": "评审打分记录表"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    allocation_id: Mapped[int] = mapped_column(BigInteger, comment="评委分配记录id")
    team_id: Mapped[int] = mapped_column(BigInteger, comment="项目id")
    criterion_id: Mapped[int] = mapped_column(BigInteger, comment="评分指标id")
    score: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), comment="单项分数")
    comment: Mapped[str | None] = mapped_column(Text, comment="评委评语")
