from sqlalchemy import BigInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


class CompetitionJudge(Base, CreateAtMixin):
    """某场比赛的评委。只记录「哪个老师是哪场比赛的评委」，不改用户的角色

    （评委是相对比赛而言的：同一位老师可以是 A 比赛的评委、B 比赛的指导老师）。
    同一比赛里，评委不能再担任任何队伍的指导老师，这条规则在 service 里两头校验。
    """

    __tablename__ = "competition_judge"
    __table_args__ = (
        UniqueConstraint("comp_id", "judge_user_id", name="uk_comp_judge"),
        {"comment": "比赛评委表（按比赛指定，老师角色不变）"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, comment="主键")
    comp_id: Mapped[int] = mapped_column(BigInteger, comment="竞赛id")
    judge_user_id: Mapped[int] = mapped_column(BigInteger, comment="评委的用户id（角色仍是 teacher）")
    create_user_id: Mapped[int] = mapped_column(BigInteger, comment="指定的管理员id")
