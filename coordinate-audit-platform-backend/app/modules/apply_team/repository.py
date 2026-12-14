from datetime import datetime

from sqlalchemy import case, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.competition.models import Competition
from app.modules.review_criterion.models import ReviewCriterion
from app.modules.review_score.models import ReviewScore
from app.modules.team_member.models import TeamMember


async def get_by_id(db: AsyncSession, team_id: int) -> ApplyTeam | None:
    return await db.get(ApplyTeam, team_id)


async def get_my_team_for_comp(
    db: AsyncSession, user_id: int, comp_id: int
) -> tuple[ApplyTeam, str] | None:
    """查询用户在某比赛下的队伍和身份（一个比赛最多一支队伍），没有则 None"""
    result = await db.execute(
        select(ApplyTeam, TeamMember.member_role)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            ApplyTeam.comp_id == comp_id,
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
    )
    row = result.first()
    return (row[0], row[1]) if row else None


async def get_student_user_ids_by_comp(db: AsyncSession, comp_id: int) -> set[int]:
    """某比赛下所有队伍的学生成员（队长+队员）用户 id 集合。

    用于“同一比赛每人只能报一支队伍”的约束校验；指导老师不算（一个老师可以
    带同一比赛的多支队伍）。
    """
    result = await db.execute(
        select(TeamMember.user_id)
        .join(ApplyTeam, ApplyTeam.id == TeamMember.team_id)
        .where(
            ApplyTeam.comp_id == comp_id,
            ApplyTeam.is_deleted == 0,
            TeamMember.is_deleted == 0,
            TeamMember.member_role.in_(["leader", "member"]),
        )
    )
    return {uid for (uid,) in result.all()}


async def list_by_user(
    db: AsyncSession,
    user_id: int,
    offset: int | None = None,
    limit: int | None = None,
    status: str | None = None,
) -> list[tuple[ApplyTeam, str]]:
    """用户所属的全部队伍（含队长/队员/指导老师身份）；传 offset 时只取其中一段。

    传 status 就只看这个申报状态的队伍（draft / submitted / teacher_pass / teacher_reject）。

    排序分五段（见 _sort_key），越需要我处理的越靠前：
    已驳回 → 未提交 → 已提交 → 已通过（比赛没结束）→ 已结束。
    """
    team_scores = _team_scores()
    stmt = (
        select(ApplyTeam, TeamMember.member_role)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        # 队伍不一定关联了比赛、也不一定有分数，所以都用外连接
        .outerjoin(Competition, Competition.id == ApplyTeam.comp_id)
        .outerjoin(team_scores, team_scores.c.team_id == ApplyTeam.id)
        .where(
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
        .where(ApplyTeam.apply_status == status if status is not None else true())
        .order_by(*_sort_key(team_scores))
    )
    if offset is not None:
        stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return [(team, role) for team, role in result.all()]


def _team_scores():
    """每支队伍的最终分数，一张两列的临时表（队伍 id、分数）。用之前要和 apply_team 连接。"""

    # 这支队伍的最终分数（各评委总分的平均值），算法和排行榜一致。
    # 分三步、都是不嵌套的子查询（嵌套的相关子查询在有的数据库上会被算错）：
    #   1) 每个评委给每支队伍的总分 total，和他打了几个指标 n
    #   2) 每场比赛有几个指标
    #   3) 只留「打全了」的评委（n 等于比赛的指标数），对他们的总分取平均
    per_judge = (
        select(
            ReviewScore.team_id.label("team_id"),
            func.sum(ReviewScore.score).label("total"),
            func.count().label("n"),
        )
        .group_by(ReviewScore.team_id, ReviewScore.judge_user_id)
        .subquery()
    )
    criteria_counts = (
        select(ReviewCriterion.comp_id.label("comp_id"), func.count().label("n"))
        .where(ReviewCriterion.is_deleted == 0)
        .group_by(ReviewCriterion.comp_id)
        .subquery()
    )
    team_scores = (
        select(
            per_judge.c.team_id.label("team_id"),
            (func.sum(per_judge.c.total) / func.count()).label("score"),
        )
        .join(ApplyTeam, ApplyTeam.id == per_judge.c.team_id)
        .join(criteria_counts, criteria_counts.c.comp_id == ApplyTeam.comp_id)
        .where(per_judge.c.n == criteria_counts.c.n)
        .group_by(per_judge.c.team_id)
        .subquery()
    )
    return team_scores


def _sort_key(team_scores) -> tuple:
    """「我的队伍」的排序规则。列表是后端分页的，必须在这里排好（最后带 id，保证翻页时顺序稳定）。

    先按「需要我处理的程度」分五段：
      1 已驳回（要改完重新提交）  2 未提交  3 已提交（等老师审核）
      4 已通过、比赛还没结束      5 已结束（申报已通过，且比赛评审截止或被关闭）
    同一段内：
      未提交 —— 比赛申报截止时间近的在前，没关联比赛 / 没填截止时间的在后
      已结束 —— 总分高的在前（没有分数的在最后）
      其余   —— 最近有更新的在前
    """
    status = ApplyTeam.apply_status
    finished = (status == "teacher_pass") & (
        (Competition.status == "closed") | (Competition.review_end < datetime.now())
    )
    segment = case(
        (status == "teacher_reject", 1),
        (status == "draft", 2),
        (status == "submitted", 3),
        (finished, 5),
        else_=4,
    )
    return (
        segment,
        # 第 2 段（未提交）：申报截止时间近的在前；没关联比赛、没填截止时间的（是 NULL）排在后面
        case((segment == 2, Competition.end_time.is_(None))).asc(),
        case((segment == 2, Competition.end_time)).asc(),
        # 第 5 段（已结束）：总分高的在前；没有分数的是 NULL，倒序时自然排在后面
        case((segment == 5, team_scores.c.score)).desc(),
        ApplyTeam.update_time.desc(),
        ApplyTeam.id.desc(),
    )


async def count_by_user(db: AsyncSession, user_id: int, status: str | None = None) -> int:
    """用户所属的队伍总数（分页用），条件和 list_by_user 一致"""
    result = await db.execute(
        select(func.count())
        .select_from(ApplyTeam)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            TeamMember.user_id == user_id,
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
        .where(ApplyTeam.apply_status == status if status is not None else true())
    )
    return result.scalar_one()


async def list_members_by_team(db: AsyncSession, team_id: int) -> list[TeamMember]:
    """队伍的全部成员记录（含队长/队友/指导老师）"""
    result = await db.execute(
        select(TeamMember)
        .where(TeamMember.team_id == team_id, TeamMember.is_deleted == 0)
        .order_by(TeamMember.id.asc())
    )
    return list(result.scalars().all())


async def add_team_with_members(
    db: AsyncSession, team: ApplyTeam, member_specs: list[tuple[int, str]]
) -> ApplyTeam:
    """原子写入：队伍 + 全部成员记录（队长/队友/指导老师）一个事务提交。

    member_specs: [(user_id, member_role)]，先 flush 拿到队伍自增 id 再写成员外键。
    """
    db.add(team)
    await db.flush()
    for user_id, member_role in member_specs:
        db.add(TeamMember(team_id=team.id, user_id=user_id, member_role=member_role))
    await db.commit()
    await db.refresh(team)
    return team
