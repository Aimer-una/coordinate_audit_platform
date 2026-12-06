from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ReviewScore(Base, CreateAtMixin, UpdateAtMixin):
    """某位评委对某支队伍的某个评分指标给出的分数。

    这场比赛的所有评委评所有队伍，所以分数直接记「队伍 + 评委 + 指标」，
    三者合起来唯一：评委改分是更新这一行，不是新增。
    """

    __tablename__ = "review_score"
    __table_args__ = (
        UniqueConstraint("team_id", "judge_user_id", "criterion_id", name="uk_score"),
        {"comment": "评审打分记录表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    team_id: Mapped[int] = mapped_column(BigInteger, comment="项目id")
    judge_user_id: Mapped[int] = mapped_column(BigInteger, comment="打分的评委用户id")
    criterion_id: Mapped[int] = mapped_column(BigInteger, comment="评分指标id")
    score: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), comment="单项分数")
    comment: Mapped[str | None] = mapped_column(Text, comment="评委评语")
